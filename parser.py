import argparse
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from requests.exceptions import HTTPError
from langdetect import detect, DetectorFactory, LangDetectException
from kagglesdk.competitions.types.competition_api_service import ApiGetCompetitionRequest
from kagglesdk.datasets.types.dataset_api_service import ApiGetDatasetRequest
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest, ApiGetKernelRequest

from keywords import (
    analysis_words, conclusion_words, data_analysis_words, hypothesis_words,
    output_words, unfinished_words,
)

DetectorFactory.seed = 0


def load_labels():
    try:
        with Path(__file__).with_name("annotations.json").open(encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def get_files(name, list_page):
    """получить список файлов датасета или соревнования
    со всех страниц Kaggle API."""
    files = []
    token = None
    seen_tokens = set()
    while token not in seen_tokens:
        seen_tokens.add(token)
        time.sleep(0.1)
        page = list_page(name, page_token=token)
        for item in page.files or []:
            files.append({
                "name": item.name,
                "format": Path(item.name).suffix,
                "size": item.total_bytes
            })
        token = page.next_page_token
        if not token:
            return files
    raise ValueError(f"Kaggle повторил токен страницы для {name}")


def get_language(cells):
    texts = ["".join(cell["source"]) for cell in cells]
    text = " ".join(texts)

    if len(text.strip()) < 100:
        return "unknown"

    try:
        language = detect(text)
    except LangDetectException:
        return "unknown"

    if language in ("ru", "en"):
        return language
    return "other"


def review_notebook(notebook, votes=None, check_outputs=True, min_votes=None, min_analysis_cells=3):
    """собрать информацию о ноутбуке: язык, число ячеек с анализом данных и возможные гипотезы и выводы автора.

    для каждой найденной гипотезы или вывода сохранить фрагмент текста и номер ячейки.
    """
    counts = Counter()
    fragments = defaultdict(list)
    text = []
    conclusion_level = 0

    for number, cell in enumerate(notebook["cells"], start=1):
        source = "".join(cell["source"])
        content = source.lower()

        if cell["cell_type"] == "markdown":
            text.append(cell)
            if len(content.strip()) > 100:
                counts["explanation_cells"] += 1
                if any(word in content for word in conclusion_words):
                    counts["conclusion_cells"] += 1

            for line in source.splitlines():
                line = line.strip()
                if line.startswith("#"):
                    level = len(line) - len(line.lstrip("#"))
                    if any(word in line.lower() for word in ("conclusion", "вывод", "заключени", "итог")):
                        conclusion_level = level
                    elif conclusion_level and level <= conclusion_level:
                        conclusion_level = 0
                if conclusion_level and any(word in line.lower() for word in unfinished_words):
                    fragments["unfinished_conclusions"].append({"cell": number, "text": line[:600]})

            clean_source = re.sub(r"<[^>]*>", " ", source)
            for paragraph in clean_source.split("\n\n"):
                paragraph = paragraph.strip()
                if len(paragraph) < 40:
                    continue
                lower = paragraph.lower()
                if len(fragments["hypothesis_fragments"]) < 3 and any(word in lower for word in hypothesis_words):
                    fragments["hypothesis_fragments"].append({"cell": number, "text": paragraph[:600]})
                if any(word in lower for word in conclusion_words):
                    if not any(word in lower for word in ("we will", "let's test")):
                        counts["result_paragraphs"] += 1
                        fragments["result_fragments"].append({"cell": number, "kind": "markdown", "text": paragraph[:600]})
                        fragments["result_fragments"] = fragments["result_fragments"][-3:]

        elif cell["cell_type"] == "code":
            counts["code_cells"] += 1
            if any(word in content for word in analysis_words):
                counts["analysis_cells"] += 1
            if any(word in content for word in data_analysis_words):
                counts["data_analysis_cells"] += 1
            if cell.get("outputs"):
                counts["output_cells"] += 1
            for output in cell.get("outputs", []):
                if output.get("output_type") == "error":
                    counts["error_cells"] += 1
                    break
                output_text = "".join(output.get("text", []))
                if not output_text:
                    output_text = "".join(output.get("data", {}).get("text/plain", []))
                if output_text.strip() and ("score_dataset(" in content or any(word in output_text.lower() for word in output_words)):
                    fragments["result_fragments"].append({"cell": number, "kind": "output", "text": output_text[:600]})
                    fragments["result_fragments"] = fragments["result_fragments"][-3:]

    language = get_language(text)
    candidate = (
        language in ("ru", "en")
        and counts["explanation_cells"] >= 2
        and counts["analysis_cells"] >= min_analysis_cells
        and counts["data_analysis_cells"] > 0
        and counts["result_paragraphs"] > 0
        and not fragments["unfinished_conclusions"]
    )
    if check_outputs and (counts["output_cells"] == 0 or counts["error_cells"] > 0):
        candidate = False
    if min_votes is not None and (votes is None or votes < min_votes):
        candidate = False

    count_keys = (
        "code_cells", "explanation_cells", "analysis_cells", "data_analysis_cells",
        "conclusion_cells", "output_cells", "result_paragraphs", "error_cells"
    )
    fragment_keys = ("hypothesis_fragments", "result_fragments", "unfinished_conclusions")
    report_counts = {key: counts[key] for key in count_keys}
    report_fragments = {key: fragments[key] for key in fragment_keys}
    common = {
        "text_language": language,
        "text_cells": len(text),
        "votes": votes,
        "candidate": candidate
    }
    return report_counts | report_fragments | common


def download_csv(name, download_file, files, folder):
    for item in files:
        if item["format"].lower() != ".csv":
            continue

        if (folder / item["name"]).exists():
            continue

        time.sleep(0.1)
        download_file(name, item["name"], path=str(folder), unzip=True)


def connect_kaggle():
    time.sleep(0.1)
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    time.sleep(0.1)
    api.authenticate()
    return api, api.build_kaggle_client()


def get_kernel(client, notebook):
    owner, name = notebook.split("/")
    request = ApiGetKernelRequest()
    request.user_name = owner
    request.kernel_slug = name
    time.sleep(0.1)
    return client.kernels.kernels_api_client.get_kernel(request)


def download_notebook(client, notebook, version):
    owner, name = notebook.split("/")
    request = ApiDownloadKernelOutputRequest()
    request.owner_slug = owner
    request.kernel_slug = name
    request.version_number = version
    request.file_path = "__notebook__.ipynb"

    time.sleep(0.1)
    with client.kernels.kernels_api_client.download_kernel_output(request) as response:
        response.raise_for_status()
        content = response.content

    downloaded = json.loads(content)
    if not isinstance(downloaded.get("cells"), list):
        raise ValueError("Скачанный файл не является ноутбуком")
    return content, downloaded


def get_metadata(obj, fields):
    data = obj.to_dict()
    return {key: data[key] if key in data else getattr(obj, key) for key in fields}


def save_notebook(api, client, args, notebook, info, content):
    owner, name = notebook.split("/")
    folder = Path("data/notebooks") / args.competition / owner / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / (name + ".ipynb")).write_bytes(content)

    metadata = get_metadata(info, ("id", "title", "author", "language"))
    save_json(folder / "metadata.json", metadata | {
        "url": "https://www.kaggle.com/code/" + notebook,
        "type": info.kernel_type,
        "version": info.current_version_number,
        "votes": info.total_votes,
        "datasets": info.dataset_data_sources or [],
        "competitions": info.competition_data_sources or []
    })

    for dataset in info.dataset_data_sources or []:
        dataset_owner, dataset_name = dataset.split("/")
        dataset_folder = Path("data/datasets") / dataset_owner / dataset_name

        request = ApiGetDatasetRequest()
        request.owner_slug = dataset_owner
        request.dataset_slug = dataset_name

        time.sleep(0.1)
        data = client.datasets.dataset_api_client.get_dataset(request)
        files = get_files(dataset, api.dataset_list_files)

        metadata = get_metadata(data, ("id", "title", "description"))
        save_json(dataset_folder / "metadata.json", metadata | {
            "url": "https://www.kaggle.com/datasets/" + dataset,
            "size": data.total_bytes,
            "license": data.license_name,
            "files": files
        })

        if args.download_csv:
            download_csv(dataset, api.dataset_download_file, files, dataset_folder)


def save_competition(api, client, args):
    request = ApiGetCompetitionRequest()
    request.competition_name = args.competition
    time.sleep(0.1)
    competition = client.competitions.competition_api_client.get_competition(request)

    folder = Path("data/competitions") / args.competition
    files = get_files(args.competition, api.competition_list_files)

    metadata = get_metadata(competition, ("id", "title", "url", "description"))
    save_json(folder / "metadata.json", metadata | {"files": files})

    if args.download_csv:
        download_csv(args.competition, api.competition_download_file, files, folder)


def run_manual(args):
    api, client = connect_kaggle()
    kernel = get_kernel(client, args.notebook)
    info = kernel.metadata
    content, _ = download_notebook(client, args.notebook, info.current_version_number)
    save_notebook(api, client, args, args.notebook, info, content)
    save_competition(api, client, args)


def run_auto(args):
    api, client = connect_kaggle()
    labels = load_labels()
    time.sleep(0.1)
    results = api.kernels_list(
        competition=args.competition, language="python", kernel_type="notebook",
        page_size=args.limit, sort_by=args.sort_by,
    )
    for item in results or []:
        notebook = item.ref
        owner, name = notebook.split("/")
        folder = Path("data/notebooks") / args.competition / owner / name
        if labels.get(notebook) == "not_suitable" or (folder / (name + ".ipynb")).exists():
            continue

        try:
            kernel = get_kernel(client, notebook)
            info = kernel.metadata
            source = json.loads(kernel.blob.source)
            thresholds = {"min_votes": args.min_votes, "min_analysis_cells": args.min_analysis_cells}
            if not review_notebook(source, info.total_votes, check_outputs=False, **thresholds)["candidate"]:
                continue

            content, downloaded = download_notebook(client, notebook, info.current_version_number)
        except HTTPError as error:
            if error.response is None or error.response.status_code != 404:
                raise
            print(f"Пропускаю {notebook}: Kaggle вернул 404")
            continue

        if review_notebook(downloaded, info.total_votes, **thresholds)["candidate"]:
            save_notebook(api, client, args, notebook, info, content)

    save_competition(api, client, args)
    run_review(args)


def run_review(args):
    """собрать отчет по всем скачанным ноутбукам и добавить ручные метки из annotations.json."""
    manual_labels = load_labels()
    report = []

    for path in sorted(Path("data/notebooks").rglob("*.ipynb")):
        try:
            with open(path, encoding="utf-8") as file:
                notebook = json.load(file)

            metadata_path = path.parent / "metadata.json"
            metadata = {}
            if metadata_path.exists():
                with open(metadata_path, encoding="utf-8") as file:
                    metadata = json.load(file)

            review = review_notebook(notebook, metadata.get("votes"), min_votes=args.min_votes,
                                     min_analysis_cells=args.min_analysis_cells)
        except (OSError, ValueError, KeyError, TypeError):
            review = {"candidate": False}

        reference = path.parent.parent.name + "/" + path.parent.name
        review["manual_label"] = manual_labels.get(reference)
        review["auto_candidate"] = review["candidate"]
        if review["manual_label"] == "not_suitable":
            review["candidate"] = False

        item = {"notebook": str(path)}
        item.update(review)
        report.append(item)

    report.sort(key=lambda item: (item["candidate"], item.get("votes") or 0), reverse=True)
    save_json(Path("data/review.json"), report)


def main():
    parser = argparse.ArgumentParser(description="Сбор и проверка ноутбуков Kaggle")
    parser.add_argument(
        "--mode",
        choices=("auto", "manual", "review"),
        default="auto",
        help="auto - найти и скачать подходящие ноутбуки, "
             "manual - скачать указанный ноутбук, "
             "review - сформировать отчет по скачанным ноутбукам"
    )
    parser.add_argument("--competition", default="bike-sharing-demand")
    parser.add_argument("--notebook", metavar="AUTHOR/SLUG")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--sort-by", default="voteCount")
    parser.add_argument("--min-votes", type=int)
    parser.add_argument("--min-analysis-cells", type=int, default=3)
    parser.add_argument("--no-csv", dest="download_csv", action="store_false")
    args = parser.parse_args()

    if args.mode == "manual":
        if not args.notebook or not re.fullmatch(r"[^/]+/[^/]+", args.notebook):
            parser.error("для manual укажи --notebook AUTHOR/SLUG")
        run_manual(args)
    elif args.mode == "auto":
        run_auto(args)
    else:
        run_review(args)


if __name__ == "__main__":
    main()
