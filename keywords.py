analysis_words = (
    "describe(", "groupby(", "value_counts(",
    "corr(", "plot(", "hist(", "barplot(",
    "boxplot(", "heatmap(", "countplot(",
    "pivot_table(", "crosstab(", "scatter("
)

data_analysis_words = (
    "describe(", "groupby(", "value_counts(",
    "corr(", "pivot_table(", "crosstab("
)

hypothesis_words = (
    "hypoth", "i suspect", "we suspect", "we expect", "we assume",
    "may indicate", "suggests a potential", "i would expect",
    "гипотез", "предполага", "ожида",
    "test whether", "evaluate whether", "determine whether",
    "examine whether", "question was raised",
    "can lead", "could improve", "could reduce",
    "should improve", "should reduce", "might explain", "проверим",
    "we can expect", "we would expect", "one would expect",
    "we anticipate that", "our assumption is", "my prediction is",
    "я полагаю, что", "мы исходим из того, что", "есть основания полагать",
    "it is odd that", "a bit odd", "contrary to expectations",
    "contrary to our expectations", "higher than expected",
    "lower than expected", "this is counterintuitive",
    "странно, что", "вопреки ожиданиям", "вопреки нашим ожиданиям",
    "неожиданно, что", "выше, чем можно было ожидать",
    "ниже, чем можно было ожидать",
    "one possible explanation", "a possible explanation", "could be due to",
    "may be due to", "might be because", "could be explained by",
    "возможное объяснение", "может объясняться", "возможно, это связано",
    "одной из причин может быть",
    "investigate whether", "verify whether", "explore whether",
    "выяснить, зависит ли", "проверить, связан", "проверить, влияет ли"
)

conclusion_words = (
    "conclusion", "insight", "finding",
    "**answer", "confirmed", "rejected", "we found", "we observed",
    "the results show", "improved", "improvement", "worsened",
    "we find", "we can see", "we can conclude", "we see",
    "this indicates", "this suggests", "shows that",
    "the chart reveals", "this chart", "supports our hypothesis",
    "findings of", "performance gain", "вывод", "заключени",
    "performs", "cut the error", "подтверд", "отверг", "получили",
    "улучшил", "ухудш", "показал",
    "the results indicate", "the analysis revealed", "the data suggest",
    "анализ выявил", "из результатов следует", "по графику видно"
)

output_words = (
    "rmse", "p-value", "p_value", "f-stat", "t-stat", "accuracy",
    "cv ", "score", "improvement", "ошибка"
)

unfinished_words = (
    "(fill in)", "[fill in]", "**fill in**", "fill in.",
    "write your own conclusion", "to adapt with your own numbers",
    "заполните вывод", "впишите результат"
)
