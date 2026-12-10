import streamlit as st
import pymupdf
from streamlit_pdf_viewer import pdf_viewer
from pathlib import Path
import re
import unicodedata

st.set_page_config(
    page_title="学習指導要領検索",
    page_icon="📚",
    layout="wide"
)

PDF_DIR = Path("pdf")
PDF_DIR.mkdir(exist_ok=True)

SUBJECTS = [
    "総則", "国語", "社会", "算数", "理科", "生活",
    "音楽", "図画工作", "家庭", "体育", "外国語",
    "道徳", "総合的な学習の時間", "特別活動"
]

DOMAINS = {
    "国語": [
        "話すこと・聞くこと",
        "書くこと",
        "読むこと",
        "知識及び技能"
    ],
    "算数": [
        "数と計算",
        "図形",
        "測定",
        "変化と関係",
        "データの活用"
    ],
    "外国語": [
        "聞くこと",
        "読むこと",
        "話すこと［やり取り］",
        "話すこと［発表］",
        "書くこと"
    ]
}

DOMAIN_PATTERNS = {
    "話すこと・聞くこと": [
        "話すこと・聞くこと",
        "話すこと、聞くこと"
    ],
    "書くこと": ["書くこと"],
    "読むこと": ["読むこと"],
    "知識及び技能": ["知識及び技能"],
    "数と計算": ["数と計算"],
    "図形": ["図形"],
    "測定": ["測定"],
    "変化と関係": ["変化と関係"],
    "データの活用": ["データの活用"],
    "聞くこと": ["聞くこと"],
    "話すこと［やり取り］": [
        "話すこと［やり取り］",
        "話すこと(やり取り)",
        "話すことやり取り"
    ],
    "話すこと［発表］": [
        "話すこと［発表］",
        "話すこと(発表)",
        "話すこと発表"
    ]
}

st.title("📚 学習指導要領・解説 検索システム")
st.write("小学校学習指導要領の資料を検索します。")
st.divider()

# PDFはアプリに同梱せず、利用者自身が公式ページから取得して配置する。
pdf_files = sorted(PDF_DIR.glob("*.pdf"))

st.header("検索条件")

if not pdf_files:
    st.warning("PDF資料が見つかりません。")
    st.write(
        "文部科学省の公式ページから必要なPDFをダウンロードし、"
        "このアプリと同じ場所にある「pdf」フォルダへ入れてください。"
    )
    st.markdown(
        "[小学校学習指導要領解説（平成29年告示）・文部科学省](https://www.mext.go.jp/a_menu/shotou/new-cs/1387014.htm)"
    )
    st.caption(
        "PDFフォルダの場所：CurriculumSearch\\pdf "
        "（配布版では、起動ファイルと同じ階層にあるpdfフォルダ）"
    )

grade = st.selectbox(
    "学年",
    ["すべて", "第1学年", "第2学年", "第3学年",
     "第4学年", "第5学年", "第6学年"]
)

subject = st.selectbox(
    "教科",
    ["すべて"] + SUBJECTS
)

domain = "すべて"

if subject in DOMAINS:
    domain = st.selectbox(
        "領域",
        ["すべて"] + DOMAINS[subject]
    )

keyword = st.text_input("キーワード")


def normalize_text(text):
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", "", text)


def get_printed_page_number(page):
    page_height = page.rect.height
    page_width = page.rect.width
    candidates = []

    for word in page.get_text("words"):
        x0, y0, x1, y1, text = word[:5]

        if y0 < page_height * 0.86:
            continue

        if re.fullmatch(r"\d{1,4}", text):
            candidates.append({
                "number": text,
                "x": (x0 + x1) / 2,
                "y": (y0 + y1) / 2
            })

    if not candidates:
        return None

    candidates.sort(
        key=lambda item: (
            abs(item["x"] - page_width / 2),
            -item["y"]
        )
    )

    return candidates[0]["number"]


def extract_paragraph(text, position):
    paragraphs = re.split(r"\n\s*\n", text)
    current_position = 0

    for paragraph in paragraphs:
        start = text.find(paragraph, current_position)

        if start == -1:
            continue

        end = start + len(paragraph)

        if start <= position < end:
            return paragraph.strip()

        current_position = end

    return text[max(0, position - 100):position + 300]


def matches_grade(text, selected_grade):
    if selected_grade == "すべて":
        return True

    number = re.search(r"\d", selected_grade).group()
    normalized_text = unicodedata.normalize("NFKC", text)

    direct_pattern = rf"第\s*{number}\s*学年"

    if re.search(direct_pattern, normalized_text):
        return True

    for other in range(1, 7):
        if other == int(number):
            continue

        pair = sorted([int(number), other])

        pair_pattern = (
            rf"第\s*{pair[0]}\s*[・、]\s*{pair[1]}\s*学年"
        )

        if re.search(pair_pattern, normalized_text):
            return True

    return False


def matches_subject(filename, selected_subject):
    if selected_subject == "すべて":
        return True

    name = Path(filename).stem
    name = normalize_text(name)

    name = re.sub(
        r"^H\d+",
        "",
        name,
        flags=re.IGNORECASE
    )

    name = re.sub(r"^平成\d+年?", "", name)

    if selected_subject == "総合的な学習の時間":
        return name.startswith("総合")

    return name.startswith(normalize_text(selected_subject))


def detect_page_domain(text, selected_subject):
    """
    ページ内にある領域見出しを探す。
    複数見つかった場合は最後に出現した領域を返す。
    """

    if selected_subject not in DOMAINS:
        return None

    normalized_text = normalize_text(text)
    found = []

    for domain_name in DOMAINS[selected_subject]:

        patterns = DOMAIN_PATTERNS.get(
            domain_name,
            [domain_name]
        )

        for pattern in patterns:
            normalized_pattern = normalize_text(pattern)
            position = normalized_text.rfind(normalized_pattern)

            if position >= 0:
                found.append((position, domain_name))

    if not found:
        return None

    found.sort(key=lambda item: item[0])

    return found[-1][1]


def matches_domain(active_domain, selected_domain):
    if selected_domain == "すべて":
        return True

    return active_domain == selected_domain


def make_highlighted_page(pdf_path, page_index, word):
    original = pymupdf.open(pdf_path)
    source_page = original[page_index]
    matches = source_page.search_for(word)

    one_page = pymupdf.open()
    one_page.insert_pdf(
        original,
        from_page=page_index,
        to_page=page_index
    )

    target_page = one_page[0]

    for rect in matches:
        annot = target_page.add_highlight_annot(rect)
        annot.set_colors(stroke=(1, 1, 0))
        annot.update()

    pdf_bytes = one_page.tobytes()

    one_page.close()
    original.close()

    return pdf_bytes, len(matches)


def change_page(key, amount):
    st.session_state[key] += amount


if st.button("検索", disabled=not pdf_files):

    if not keyword.strip():
        st.warning("キーワードを入力してください。")

    else:
        target_files = [
            pdf_file for pdf_file in pdf_files
            if matches_subject(pdf_file.name, subject)
        ]

        results = []

        for key in list(st.session_state.keys()):
            if key.startswith("page_nav_"):
                del st.session_state[key]

        for pdf_file in target_files:

            try:
                document = pymupdf.open(pdf_file)

                # PDFごとに領域情報を初期化
                active_domain = None

                for page_index, page in enumerate(document):

                    text = page.get_text()

                    # ページ内の領域見出しを検出
                    detected_domain = detect_page_domain(
                        text,
                        subject
                    )

                    # 新しい見出しがあれば領域を更新
                    if detected_domain is not None:
                        active_domain = detected_domain

                    # キーワードがないページは除外
                    if keyword.lower() not in text.lower():
                        continue

                    # 学年による絞り込み
                    if not matches_grade(text, grade):
                        continue

                    # 領域による絞り込み
                    if not matches_domain(active_domain, domain):
                        continue

                    position = text.lower().find(keyword.lower())

                    paragraph = extract_paragraph(
                        text,
                        position
                    )

                    printed_number = get_printed_page_number(page)

                    results.append({
                        "file": pdf_file.name,
                        "path": str(pdf_file),
                        "page_index": page_index,
                        "page_number": page_index + 1,
                        "printed_number": printed_number,
                        "paragraph": paragraph,
                        "domain": active_domain
                    })

                document.close()

            except Exception as e:
                st.error(
                    f"{pdf_file.name} の読み込みに失敗しました: {e}"
                )

        st.session_state["results"] = results
        st.session_state["last_keyword"] = keyword

if "results" in st.session_state:

    results = st.session_state["results"]
    search_word = st.session_state["last_keyword"]

    st.subheader(f"検索結果：{len(results)}ページ")

    if results:

        for i, result in enumerate(results):

            if result["printed_number"]:
                page_label = f"印刷ページ {result['printed_number']}"
            else:
                page_label = (
                    f"印刷ページ不明（PDF通し {result['page_number']}）"
                )

            title = f"{result['file']} ｜ {page_label}"

            with st.expander(title):

                copy_text = (
                    f"【出典】{result['file']}\n"
                    f"【印刷ページ】"
                    f"{result['printed_number'] or '不明'}\n"
                    f"【PDF通しページ】{result['page_number']}\n"
                    f"【領域】{result['domain'] or '不明'}\n\n"
                    f"{result['paragraph']}"
                )

                st.markdown("**コピー用テキスト**")
                st.caption("右上のコピーアイコンから一括コピーできます。")
                st.code(copy_text, language=None)

                nav_key = f"page_nav_{i}"

                if nav_key not in st.session_state:
                    st.session_state[nav_key] = result["page_index"]

                doc = pymupdf.open(result["path"])
                total_pages = len(doc)
                doc.close()

                col1, col2, col3 = st.columns([1, 2, 1])

                with col1:
                    st.button(
                        "← 前のページ",
                        key=f"prev_{i}",
                        disabled=st.session_state[nav_key] <= 0,
                        on_click=change_page,
                        args=(nav_key, -1)
                    )

                with col2:
                    st.markdown(
                        f"<center>PDF "
                        f"{st.session_state[nav_key] + 1} / "
                        f"{total_pages} ページ</center>",
                        unsafe_allow_html=True
                    )

                with col3:
                    st.button(
                        "次のページ →",
                        key=f"next_{i}",
                        disabled=st.session_state[nav_key] >= total_pages - 1,
                        on_click=change_page,
                        args=(nav_key, 1)
                    )

                try:
                    pdf_bytes, marker_count = make_highlighted_page(
                        result["path"],
                        st.session_state[nav_key],
                        search_word
                    )

                    if marker_count == 0:
                        st.warning(
                            "このページでは検索語の位置を特定できませんでした。"
                        )
                    else:
                        st.caption(
                            f"黄色マーカー：{marker_count}か所"
                        )

                    pdf_viewer(
                        input=pdf_bytes,
                        width=900,
                        height=900,
                        key=f"viewer_{i}_{st.session_state[nav_key]}"
                    )

                except Exception as e:
                    st.error(f"PDF表示エラー：{e}")

    else:
        st.info("該当する文章は見つかりませんでした。")

st.divider()
st.subheader("登録済み資料")

if pdf_files:
    for pdf_file in pdf_files:
        st.write("📄", pdf_file.name)
else:
    st.info("PDF資料がまだ登録されていません。")

st.divider()
st.subheader("出典・利用条件")

sources_file = Path("sources.txt")

if sources_file.exists():
    st.text(sources_file.read_text(encoding="utf-8-sig"))
else:
    st.warning("出典情報ファイルが見つかりません。")
