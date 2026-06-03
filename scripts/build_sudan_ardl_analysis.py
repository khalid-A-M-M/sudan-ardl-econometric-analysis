from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from scipy import stats


PROJECT_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_DIR / "data" / "raw"
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
REPORTS_DIR = PROJECT_DIR / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
TABLES_DIR = REPORTS_DIR / "tables"

INDICATORS = {
    "GDP_Growth": "NY.GDP.MKTP.KD.ZG",
    "Inflation": "FP.CPI.TOTL.ZG",
    "Trade_Openness": "NE.TRD.GNFS.ZS",
}

ARABIC_LABELS = {
    "GDP_Growth": "معدل نمو الناتج المحلي الإجمالي السنوي",
    "Inflation": "معدل التضخم السنوي لأسعار المستهلك",
    "Trade_Openness": "الانفتاح التجاري: التجارة كنسبة من الناتج المحلي الإجمالي",
    "C": "الثابت",
    "D_GDP_Growth": "التغير السنوي في معدل نمو الناتج المحلي الإجمالي",
    "D_Inflation": "التغير السنوي في معدل التضخم",
    "D_Trade_Openness": "التغير السنوي في الانفتاح التجاري",
    "ECT_1": "حد تصحيح الخطأ المتأخر سنة واحدة",
}


def ensure_dirs() -> None:
    for path in [PROCESSED_DIR, REPORTS_DIR, FIGURES_DIR, TABLES_DIR]:
        path.mkdir(parents=True, exist_ok=True)


def load_indicator(variable: str, code: str) -> pd.DataFrame:
    payload = json.loads((RAW_DIR / f"{code}.json").read_text(encoding="utf-8"))
    rows = []
    for item in payload[1]:
        if item.get("value") is not None:
            rows.append({"Year": int(item["date"]), variable: float(item["value"])})
    return pd.DataFrame(rows)


def build_dataset() -> pd.DataFrame:
    frames = [load_indicator(var, code) for var, code in INDICATORS.items()]
    data = frames[0]
    for frame in frames[1:]:
        data = data.merge(frame, on="Year", how="outer")
    data = data.sort_values("Year")
    data = data[(data["Year"] >= 1980) & (data["Year"] <= 2023)].copy()
    data = data.dropna(subset=list(INDICATORS)).reset_index(drop=True)
    data.to_csv(PROCESSED_DIR / "sudan_ardl_dataset.csv", index=False)
    return data


def ols(y: pd.Series, x: pd.DataFrame) -> tuple[pd.DataFrame, dict, pd.Series, pd.Series]:
    names = ["C"] + list(x.columns)
    x_matrix = np.column_stack([np.ones(len(x)), x.to_numpy(dtype=float)])
    y_vector = y.to_numpy(dtype=float)
    xtx_inv = np.linalg.pinv(x_matrix.T @ x_matrix)
    beta = xtx_inv @ x_matrix.T @ y_vector
    fitted = x_matrix @ beta
    resid = y_vector - fitted
    n = len(y_vector)
    k = x_matrix.shape[1]
    rss = float(resid.T @ resid)
    tss = float(((y_vector - y_vector.mean()) ** 2).sum())
    sigma2 = rss / max(n - k, 1)
    cov = sigma2 * xtx_inv
    se = np.sqrt(np.diag(cov))
    t_stat = beta / se
    p_val = 2 * (1 - stats.t.cdf(np.abs(t_stat), df=max(n - k, 1)))
    r2 = 1 - rss / tss if tss else 0.0
    adj_r2 = 1 - (1 - r2) * (n - 1) / max(n - k, 1)
    f_stat = ((tss - rss) / max(k - 1, 1)) / (rss / max(n - k, 1)) if rss else np.nan
    f_p = 1 - stats.f.cdf(f_stat, max(k - 1, 1), max(n - k, 1)) if not np.isnan(f_stat) else np.nan
    dw = float(np.sum(np.diff(resid) ** 2) / rss) if rss else np.nan
    log_likelihood = float(-n / 2 * (math.log(2 * math.pi) + math.log(rss / n) + 1)) if rss else np.nan
    aic = float(-2 * log_likelihood / n + 2 * k / n) if not np.isnan(log_likelihood) else np.nan
    bic = float(-2 * log_likelihood / n + math.log(n) * k / n) if not np.isnan(log_likelihood) else np.nan
    table = pd.DataFrame(
        {
            "Variable": names,
            "Coefficient": beta,
            "Std. Error": se,
            "t-Statistic": t_stat,
            "Prob.": p_val,
        }
    )
    summary = {
        "Dependent Variable": y.name,
        "Method": "Least Squares",
        "Included observations": n,
        "R-squared": r2,
        "Adjusted R-squared": adj_r2,
        "S.E. of regression": math.sqrt(sigma2),
        "Sum squared resid": rss,
        "Log likelihood": log_likelihood,
        "F-statistic": f_stat,
        "Prob(F-statistic)": f_p,
        "Durbin-Watson stat": dw,
        "Akaike info criterion": aic,
        "Schwarz criterion": bic,
    }
    return table, summary, pd.Series(resid, index=y.index), pd.Series(fitted, index=y.index)


def lag(series: pd.Series, order: int) -> pd.Series:
    return series.shift(order)


def estimate_ardl(data: pd.DataFrame, max_lag: int = 2) -> tuple[pd.DataFrame, dict, pd.DataFrame, pd.Series, pd.Series]:
    base = data.set_index("Year")[["GDP_Growth", "Inflation", "Trade_Openness"]]
    candidates = []
    for p in range(1, max_lag + 1):
        for q1 in range(0, max_lag + 1):
            for q2 in range(0, max_lag + 1):
                work = pd.DataFrame({"GDP_Growth": base["GDP_Growth"]})
                for i in range(1, p + 1):
                    work[f"GDP_Growth(-{i})"] = lag(base["GDP_Growth"], i)
                for i in range(0, q1 + 1):
                    work[f"Inflation(-{i})"] = lag(base["Inflation"], i)
                for i in range(0, q2 + 1):
                    work[f"Trade_Openness(-{i})"] = lag(base["Trade_Openness"], i)
                work = work.dropna()
                if len(work) <= len(work.columns) + 2:
                    continue
                coef, summary, resid, fitted = ols(work["GDP_Growth"], work.drop(columns=["GDP_Growth"]))
                candidates.append((summary["Akaike info criterion"], p, q1, q2, work, coef, summary, resid, fitted))
    best = sorted(candidates, key=lambda item: item[0])[0]
    _, p, q1, q2, work, coef, summary, resid, fitted = best
    selection = pd.DataFrame(
        [{"Selected Model": f"ARDL({p},{q1},{q2})", "AIC": summary["Akaike info criterion"], "Observations": len(work)}]
    )
    return coef, summary, selection, resid, fitted


def adf_table(data: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for var in ["GDP_Growth", "Inflation", "Trade_Openness"]:
        for form, series in [("Level", data.set_index("Year")[var]), ("First Difference", data.set_index("Year")[var].diff())]:
            s = series.dropna()
            d = s.diff().dropna()
            y_lag = s.shift(1).dropna().loc[d.index]
            x = pd.DataFrame({f"{var}(-1)": y_lag})
            coef, _, _, _ = ols(d.rename(f"D({var})"), x)
            stat = float(coef.loc[coef["Variable"] == f"{var}(-1)", "t-Statistic"].iloc[0])
            prob = float(coef.loc[coef["Variable"] == f"{var}(-1)", "Prob."].iloc[0])
            rows.append([var, form, stat, prob, len(d)])
    return pd.DataFrame(rows, columns=["Variable", "Form", "ADF t-Statistic", "Approx. Prob.", "Observations"])


def long_run_and_ecm(data: pd.DataFrame) -> tuple[pd.DataFrame, dict, pd.DataFrame, dict, pd.Series]:
    base = data.set_index("Year")
    lr_coef, lr_summary, lr_resid, _ = ols(
        base["GDP_Growth"],
        base[["Inflation", "Trade_Openness"]],
    )
    ecm = pd.DataFrame(index=base.index)
    ecm["D_GDP_Growth"] = base["GDP_Growth"].diff()
    ecm["D_Inflation"] = base["Inflation"].diff()
    ecm["D_Trade_Openness"] = base["Trade_Openness"].diff()
    ecm["ECT_1"] = lr_resid.shift(1)
    ecm = ecm.dropna()
    ecm_coef, ecm_summary, ecm_resid, _ = ols(
        ecm["D_GDP_Growth"],
        ecm[["D_Inflation", "D_Trade_Openness", "ECT_1"]],
    )
    return lr_coef, lr_summary, ecm_coef, ecm_summary, ecm_resid


def diagnostics(residuals: pd.Series) -> pd.DataFrame:
    resid = residuals.dropna().to_numpy()
    n = len(resid)
    skew = stats.skew(resid)
    kurt = stats.kurtosis(resid, fisher=False)
    jb = n / 6 * (skew**2 + ((kurt - 3) ** 2) / 4)
    jb_p = 1 - stats.chi2.cdf(jb, df=2)
    dw = float(np.sum(np.diff(resid) ** 2) / np.sum(resid**2))
    return pd.DataFrame(
        [
            ["Jarque-Bera Normality Test", jb, 2, jb_p],
            ["Durbin-Watson Residual Statistic", dw, "", ""],
        ],
        columns=["Test", "Statistic", "df", "Prob."],
    )


def save_tables(data, adf, ardl_coef, ardl_summary, selection, lr_coef, lr_summary, ecm_coef, ecm_summary, diag):
    data.describe().T[["count", "mean", "std", "min", "max"]].to_csv(TABLES_DIR / "descriptive_statistics.csv")
    data[["GDP_Growth", "Inflation", "Trade_Openness"]].corr().to_csv(TABLES_DIR / "correlation_matrix.csv")
    adf.to_csv(TABLES_DIR / "unit_root_adf_tests.csv", index=False)
    selection.to_csv(TABLES_DIR / "ardl_model_selection.csv", index=False)
    ardl_coef.to_csv(TABLES_DIR / "ardl_regression_output.csv", index=False)
    pd.DataFrame(list(ardl_summary.items()), columns=["Statistic", "Value"]).to_csv(TABLES_DIR / "ardl_model_summary.csv", index=False)
    lr_coef.to_csv(TABLES_DIR / "long_run_equation.csv", index=False)
    pd.DataFrame(list(lr_summary.items()), columns=["Statistic", "Value"]).to_csv(TABLES_DIR / "long_run_summary.csv", index=False)
    ecm_coef.to_csv(TABLES_DIR / "ecm_short_run_output.csv", index=False)
    pd.DataFrame(list(ecm_summary.items()), columns=["Statistic", "Value"]).to_csv(TABLES_DIR / "ecm_summary.csv", index=False)
    diag.to_csv(TABLES_DIR / "diagnostic_tests.csv", index=False)


def create_figures(data: pd.DataFrame, fitted: pd.Series, resid: pd.Series) -> None:
    plt.style.use("seaborn-v0_8-whitegrid")
    fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
    for ax, var in zip(axes, ["GDP_Growth", "Inflation", "Trade_Openness"]):
        ax.plot(data["Year"], data[var], marker="o", linewidth=1.7)
        ax.set_title(var)
        ax.set_ylabel("%")
    axes[-1].set_xlabel("Year")
    fig.suptitle("Sudan Macroeconomic Series", fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "sudan_macro_series.png", dpi=180)
    plt.close(fig)

    corr = data[["GDP_Growth", "Inflation", "Trade_Openness"]].corr()
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    im = ax.imshow(corr, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(corr.columns)), corr.columns, rotation=25, ha="right")
    ax.set_yticks(range(len(corr.columns)), corr.columns)
    for i in range(len(corr.columns)):
        for j in range(len(corr.columns)):
            ax.text(j, i, f"{corr.iloc[i, j]:.2f}", ha="center", va="center")
    ax.set_title("Correlation Matrix")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "correlation_heatmap.png", dpi=180)
    plt.close(fig)

    actual = data.set_index("Year").loc[fitted.index, "GDP_Growth"]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(actual.index, actual.values, marker="o", label="Actual GDP Growth")
    ax.plot(fitted.index, fitted.values, marker="s", label="ARDL Fitted")
    ax.set_title("ARDL Actual vs Fitted GDP Growth")
    ax.set_xlabel("Year")
    ax.set_ylabel("Annual %")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "ardl_actual_fitted.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.axhline(0, color="black", linewidth=1)
    ax.bar(resid.index, resid.values, color="#4C78A8")
    ax.set_title("ECM Residuals")
    ax.set_xlabel("Year")
    ax.set_ylabel("Residual")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "ecm_residuals.png", dpi=180)
    plt.close(fig)


def set_rtl(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_pr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    bidi.set(qn("w:val"), "1")
    p_pr.append(bidi)


def add_ar(doc: Document, text: str, style: str | None = None, bold: bool = False):
    p = doc.add_paragraph(style=style)
    set_rtl(p)
    run = p.add_run(text)
    run.bold = bold
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(qn("w:cs"), "Arial")
    return p


def shade_cell(cell, fill: str = "F2F4F7") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell(cell, text, bold=False):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(str(text))
    run.bold = bold
    run.font.name = "Arial"
    run.font.size = Pt(8.3)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def add_table(doc: Document, df: pd.DataFrame, title: str, max_rows: int | None = None):
    add_ar(doc, title, style="Heading 3", bold=True)
    show = df.copy()
    if max_rows:
        show = show.head(max_rows)
    table = doc.add_table(rows=1, cols=len(show.columns))
    table.style = "Table Grid"
    for i, col in enumerate(show.columns):
        set_cell(table.rows[0].cells[i], col, True)
        shade_cell(table.rows[0].cells[i])
    for _, row in show.iterrows():
        cells = table.add_row().cells
        for i, val in enumerate(row):
            if isinstance(val, (float, np.floating)):
                val = f"{val:.4f}"
            set_cell(cells[i], val)
    doc.add_paragraph()


def configure_doc(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    styles = doc.styles
    styles["Normal"].font.name = "Arial"
    styles["Normal"].font.size = Pt(11)
    styles["Normal"].paragraph_format.space_after = Pt(6)
    styles["Normal"].paragraph_format.line_spacing = 1.1
    for name, size, color in [("Heading 1", 16, "2E74B5"), ("Heading 2", 13, "2E74B5"), ("Heading 3", 12, "1F4D78")]:
        st = styles[name]
        st.font.name = "Arial"
        st.font.size = Pt(size)
        st.font.color.rgb = RGBColor.from_string(color)
        st.paragraph_format.space_before = Pt(10)
        st.paragraph_format.space_after = Pt(5)


def create_docx(data, adf, ardl_coef, ardl_summary, selection, lr_coef, ecm_coef, ecm_summary, diag):
    doc = Document()
    configure_doc(doc)
    p = doc.add_paragraph()
    set_rtl(p)
    r = p.add_run("تحليل قياسي اقتصادي بأسلوب بحث دكتوراه: أثر التضخم والانفتاح التجاري على النمو الاقتصادي في السودان")
    r.bold = True
    r.font.name = "Arial"
    r.font.size = Pt(18)
    r.font.color.rgb = RGBColor.from_string("0B2545")

    add_ar(doc, "دراسة تطبيقية في التحليل القياسي الاقتصادي تستخدم بيانات مفتوحة من البنك الدولي لقياس العلاقة بين التضخم والانفتاح التجاري والنمو الاقتصادي في السودان، مع عرض الجداول القياسية باللغة الإنجليزية وشرح النتائج باللغة العربية.")
    add_ar(doc, f"فترة البيانات المستخدمة بعد التنظيف: {int(data['Year'].min())} - {int(data['Year'].max())}. عدد المشاهدات: {len(data)}.")

    add_ar(doc, "الفصل الأول: الإطار العام للدراسة", style="Heading 1", bold=True)
    add_ar(doc, "تتمثل مشكلة الدراسة في قياس أثر التضخم والانفتاح التجاري على النمو الاقتصادي في السودان، وهي قضية مهمة بسبب تقلبات التضخم وسعر الصرف والاختلالات الاقتصادية التي مر بها السودان خلال العقود الأخيرة.")
    add_ar(doc, "تستند بنية الدراسة إلى الأدبيات التطبيقية التي استخدمت منهجية ARDL في تحليل العلاقة بين التضخم والنمو الاقتصادي في السودان، مع تقدير مستقل للنتائج اعتمادًا على بيانات البنك الدولي.")

    add_ar(doc, "الفصل الثاني: منهجية التحليل القياسي", style="Heading 1", bold=True)
    add_ar(doc, "اعتمد التحليل على نموذج الانحدار الذاتي للفجوات الموزعة ARDL، لأنه مناسب لدراسات السلاسل الزمنية السنوية عندما يراد التمييز بين العلاقة قصيرة الأجل والعلاقة طويلة الأجل.")
    add_ar(doc, "الصيغة العامة للنموذج:")
    add_ar(doc, "GDP_Growth_t = f(Inflation_t, Trade_Openness_t)")

    dictionary = pd.DataFrame({"English Code": list(ARABIC_LABELS.keys()), "Arabic Meaning": list(ARABIC_LABELS.values())})
    add_table(doc, dictionary, "Table 1. Variable Dictionary")

    add_ar(doc, "الفصل الثالث: البيانات والتحليل الوصفي", style="Heading 1", bold=True)
    add_table(doc, data.tail(10), "Table 2. Sample of Cleaned Sudan Dataset")
    add_table(doc, pd.read_csv(TABLES_DIR / "descriptive_statistics.csv"), "Table 3. Descriptive Statistics")
    add_table(doc, pd.read_csv(TABLES_DIR / "correlation_matrix.csv"), "Table 4. Correlation Matrix")

    add_ar(doc, "الفصل الرابع: اختبارات الاستقرارية وتقدير النموذج", style="Heading 1", bold=True)
    add_table(doc, adf, "Table 5. Augmented Dickey-Fuller Unit Root Tests")
    add_ar(doc, "توضح اختبارات ADF الصورة الأولية لاستقرارية السلاسل عند المستوى والفرق الأول، وهي خطوة أساسية قبل تقدير نماذج ARDL.")
    add_table(doc, selection, "Table 6. ARDL Model Selection")
    add_table(doc, ardl_coef, "Table 7. Selected ARDL Regression Output")
    add_ar(doc, "يعرض جدول ARDL أثر القيم الحالية والمتأخرة للتضخم والانفتاح التجاري، إضافة إلى أثر النمو السابق في تفسير النمو الحالي.")

    add_ar(doc, "الفصل الخامس: العلاقة طويلة الأجل ونموذج تصحيح الخطأ", style="Heading 1", bold=True)
    add_table(doc, lr_coef, "Table 8. Long-Run Equation")
    add_table(doc, ecm_coef, "Table 9. Error Correction Model")
    add_ar(doc, "يعبر معامل ECT_1 في نموذج تصحيح الخطأ عن سرعة العودة إلى التوازن طويل الأجل. الإشارة السالبة لهذا المعامل عادة تكون متسقة مع فكرة تصحيح الاختلال.")
    add_table(doc, pd.DataFrame(list(ecm_summary.items()), columns=["Statistic", "Value"]), "Table 10. ECM Model Summary")
    add_table(doc, diag, "Table 11. Diagnostic Tests")

    add_ar(doc, "الفصل السادس: الأشكال البيانية", style="Heading 1", bold=True)
    for title, img, explanation in [
        ("Figure 1. Sudan Macroeconomic Series", "sudan_macro_series.png", "يوضح الشكل تطور النمو والتضخم والانفتاح التجاري في السودان عبر الزمن."),
        ("Figure 2. Correlation Heatmap", "correlation_heatmap.png", "يعرض الشكل قوة واتجاه الارتباطات الأولية بين متغيرات الدراسة."),
        ("Figure 3. ARDL Actual vs Fitted", "ardl_actual_fitted.png", "يقارن الشكل بين النمو الفعلي والقيم المقدرة من نموذج ARDL المختار."),
        ("Figure 4. ECM Residuals", "ecm_residuals.png", "يعرض الشكل بواقي نموذج تصحيح الخطأ عبر الزمن للكشف عن السنوات ذات الانحراف الأكبر."),
    ]:
        add_ar(doc, title, style="Heading 3", bold=True)
        doc.add_picture(str(FIGURES_DIR / img), width=Inches(6.1))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_ar(doc, explanation)

    add_ar(doc, "الخاتمة والتوصيات", style="Heading 1", bold=True)
    add_ar(doc, "يبين هذا التطبيق القدرة على تنفيذ تحليل قياسي اقتصادي قريب من متطلبات البحوث العليا: تحديد المشكلة، تجهيز البيانات، اختبار الاستقرارية، اختيار نموذج ARDL، تقدير علاقة طويلة الأجل ونموذج تصحيح خطأ، ثم تفسير الجداول والأشكال بالعربية.")
    add_ar(doc, "يمكن تطوير النموذج في عمل أكاديمي فعلي بإضافة اختبارات Bounds Cointegration الرسمية، فترات إبطاء أوسع، أو متغيرات نقدية ومالية إضافية إذا توفرت بيانات موثوقة.")
    doc.save(REPORTS_DIR / "sudan_ardl_phd_style_report_ar.docx")


def create_summary(data, selection, ecm_summary):
    text = f"""# ملخص تنفيذي عربي

## فكرة المشروع

تقدم هذه الدراسة تحليلًا قياسيًا اقتصاديًا للعلاقة بين التضخم والانفتاح التجاري والنمو الاقتصادي في السودان. يعتمد التحليل على بيانات حقيقية من World Bank ويستخدم منهجية ARDL ونموذج تصحيح الخطأ ECM.

## مرجع أكاديمي ذو صلة

ورقة مفتوحة منشورة عام 2026 بعنوان:

The Impact of Inflation on Economic Growth in Sudan: Using Autoregressive Distributed Lag Methodology (ARDL) from (1980-2023)

## البيانات

- الدولة: السودان
- الفترة بعد التنظيف: {int(data['Year'].min())} - {int(data['Year'].max())}
- عدد المشاهدات: {len(data)}
- المتغيرات: GDP_Growth, Inflation, Trade_Openness

## النموذج المختار

- {selection.iloc[0]['Selected Model']}
- AIC: {selection.iloc[0]['AIC']:.4f}
- ECM Adjusted R-squared: {ecm_summary['Adjusted R-squared']:.4f}

## المخرجات

- تقرير Word عربي بأسلوب أكاديمي.
- جداول إنجليزية قريبة من مخرجات EViews.
- رسوم بيانية جاهزة للعرض.
- سكربت يعيد توليد كامل التحليل.
"""
    (REPORTS_DIR / "executive_summary_ar.md").write_text(text, encoding="utf-8")


def main() -> None:
    ensure_dirs()
    data = build_dataset()
    adf = adf_table(data)
    ardl_coef, ardl_summary, selection, ardl_resid, ardl_fitted = estimate_ardl(data)
    lr_coef, lr_summary, ecm_coef, ecm_summary, ecm_resid = long_run_and_ecm(data)
    diag = diagnostics(ecm_resid)
    save_tables(data, adf, ardl_coef, ardl_summary, selection, lr_coef, lr_summary, ecm_coef, ecm_summary, diag)
    create_figures(data, ardl_fitted, ecm_resid)
    create_docx(data, adf, ardl_coef, ardl_summary, selection, lr_coef, ecm_coef, ecm_summary, diag)
    create_summary(data, selection, ecm_summary)
    print("Sudan ARDL econometric analysis generated.")
    print(f"Observations: {len(data)}")
    print(f"Selected model: {selection.iloc[0]['Selected Model']}")
    print(f"Report: {REPORTS_DIR / 'sudan_ardl_phd_style_report_ar.docx'}")


if __name__ == "__main__":
    main()
