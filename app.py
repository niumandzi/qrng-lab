"""One-page local QRNG experiment."""

import streamlit as st

from experiment import (
    MAX_BASE_SEED,
    Run,
    SOURCES,
    export_csv,
    export_txt,
    generate_bits,
    generate_comparison,
    summarize,
)


SOURCE_NAMES = {
    "random": "Python random",
    "secrets": "Python secrets",
    "aer": "Qiskit Aer · симуляция",
}
DIAGRAM_WITH_H = "|0⟩ ── H ── M → 0 или 1"
DIAGRAM_WITHOUT_H = "|0⟩ ────── M → 0"
MOSAIC_SIZE = 256


def read_base_seed(raw: str) -> int | None:
    if not raw.strip():
        return None
    seed = int(raw)
    if not 0 <= seed <= MAX_BASE_SEED:
        raise ValueError(f"Seed должен быть от 0 до {MAX_BASE_SEED}.")
    return seed


def run_label(run: Run) -> str:
    source = "Aer" if run.source == "aer" else run.source
    return f"{source} №{run.number}"


def render_mosaic(preview: str) -> None:
    tiles = "".join(f"<span class='bit-{bit}'>{bit}</span>" for bit in preview)
    st.markdown(
        "<style>.mosaic{display:grid;grid-template-columns:repeat(16,minmax(0,1fr));"
        "gap:3px;max-width:600px}.mosaic span{border-radius:4px;text-align:center;"
        "padding:3px 0;font:600 12px monospace}.bit-0{background:#dbeafe;color:#17457b}"
        ".bit-1{background:#156f77;color:white}</style>"
        f"<div class='mosaic'>{tiles}</div>",
        unsafe_allow_html=True,
    )


def show_live_demo() -> None:
    count = 1024
    seeds = range(73, 76)
    st.title("Один кубит, два опыта")
    st.caption("Симуляция Qiskit Aer · 1 024 бита × 3 прогона · seed 73–75")
    experiment, mosaic = st.columns(2, gap="medium")
    with experiment.container(border=True):
        st.subheader("Схема Aer")
        hadamard = st.toggle("Вентиль Адамара H", value=True, key="demo_hadamard")
        st.code(DIAGRAM_WITH_H if hadamard else DIAGRAM_WITHOUT_H, language=None)
        samples = [generate_bits("aer", count, seed, hadamard=hadamard) for seed in seeds]
        ones = sum(bits.count("1") for bits in samples)
        total = count * len(samples)
        st.metric("Измеренная доля единиц", f"{100 * ones / total:.1f}%")
        st.caption(f"Измерено в Aer · {ones} из {total} бит по всем прогонам.")
    with mosaic.container(border=True):
        st.subheader("Битовая мозаика")
        st.caption(f"Первые {MOSAIC_SIZE} бит первого прогона с seed {seeds[0]}.")
        render_mosaic(samples[0][:MOSAIC_SIZE])
    st.markdown("[Полное сравнение трёх источников](/)")


st.set_page_config(page_title="QRNG Lab", page_icon="⚛️", layout="wide")
if st.query_params.get("demo") == "1":
    show_live_demo()
    st.stop()

st.title("QRNG Lab")
st.caption("Один кубит · три источника · исходные биты")
st.info(
    "Qiskit Aer исполняет квантовую схему на обычном компьютере. "
    "Это классическая симуляция, а не физический QRNG."
)

with st.container(border=True):
    st.subheader("Настройка опыта")
    first, second, third = st.columns([1, 1, 2])
    with first:
        count = st.number_input(
            "Бит на источник за запуск", min_value=32, max_value=8192,
            value=1024, step=32, key="sample_size",
        )
    with second:
        repeats = st.number_input(
            "Запусков на источник", min_value=1, max_value=5,
            value=3, step=1, key="repeats",
        )
    with third:
        raw_seed = st.text_input(
            "Базовый seed (необязательно)", placeholder="Пусто = новая выборка",
            help="Для random и Aer запуск №i получает seed + i - 1. secrets не использует seed.",
        )
    without_h = st.toggle("Контрольный режим: убрать H в Aer", value=False)
    if st.button("Сгенерировать сравнение", type="primary", key="generate"):
        try:
            base_seed = read_base_seed(raw_seed)
        except ValueError:
            st.error(f"Укажите целое число от 0 до {MAX_BASE_SEED} или оставьте поле пустым.")
        else:
            with st.spinner("Получаем биты трёх источников..."):
                st.session_state["runs"] = generate_comparison(
                    int(count), int(repeats), hadamard=not without_h, base_seed=base_seed
                )

runs = st.session_state.get("runs")
if not runs:
    st.caption("Задайте параметры и запустите сравнение.")
    st.stop()

sample_size = len(runs[0].bits)
run_count = max(run.number for run in runs)
aer_runs = [run for run in runs if run.source == "aer"]
quantum_mode = aer_runs[0].mode
st.caption(
    f"Показаны сохранённые результаты: {sample_size} бит × {run_count} запуска на источник; "
    f"Aer: {quantum_mode}. Изменение настроек применяется после новой генерации."
)

st.subheader("1. Схема и контроль")
ran_with_h = quantum_mode.startswith("H")
aer_ones = sum(run.bits.count("1") for run in aer_runs)
aer_bits = sum(len(run.bits) for run in aer_runs)
schemes = (
    ("С H", DIAGRAM_WITH_H, True, "50%"),
    ("Без H", DIAGRAM_WITHOUT_H, False, "0%"),
)
for column, (title, diagram, uses_h, ideal_share) in zip(st.columns(2), schemes):
    with column.container(border=True):
        st.markdown(f"**{title}**")
        st.code(diagram, language=None)
        if uses_h == ran_with_h:
            st.metric("Доля единиц", f"{100 * aer_ones / aer_bits:.1f}%")
            st.caption(f"Измерено в Aer · {aer_ones} из {aer_bits} бит по всем прогонам.")
        else:
            st.metric("Доля единиц", ideal_share)
            st.caption("Теория идеальной схемы.")
st.caption("Каждое измерение начинается с подготовки |0⟩.")

st.subheader("2. Битовая мозаика")
source = st.selectbox(
    "Источник мозаики", SOURCES, index=SOURCES.index("aer"),
    format_func=SOURCE_NAMES.get, key="mosaic_source",
)
number = st.selectbox("Номер запуска", range(1, run_count + 1))
selected = next(run for run in runs if run.source == source and run.number == number)
preview = selected.bits[:MOSAIC_SIZE]
st.caption(
    f"{SOURCE_NAMES[source]}, запуск {number}: первые {len(preview)} из {len(selected.bits)} бит "
    "в исходном порядке; остальные доступны в файлах."
)
render_mosaic(preview)

st.subheader("3. Баланс и соседние биты")
balance_rows = []
metric_rows = []
for run in runs:
    summary = summarize(run.bits)
    label = run_label(run)
    balance_rows.append({
        "Запуск": label,
        "Нули, %": 100 * summary.zeros / sample_size,
        "Единицы, %": 100 * summary.ones / sample_size,
    })
    metric_rows.append({
        "Запуск": label,
        "Самая длинная серия": summary.longest_streak,
        "Корреляция соседей": (
            f"{summary.lag1_correlation:.3f}"
            if summary.lag1_correlation is not None else "не определена"
        ),
    })
st.bar_chart(
    balance_rows, x="Запуск", y=["Нули, %", "Единицы, %"],
    color=["#8BADBF", "#08796D"], stack=True,
)
st.dataframe(metric_rows, hide_index=True, width="stretch")
st.caption(
    "Корреляция Пирсона между соседними битами не определена для постоянной "
    "последовательности. Баланс и серии не доказывают криптографическую безопасность."
)

st.subheader("4. Время и разброс запусков")
timing_rows = [{
    "Запуск": run_label(run),
    "Миллисекунды": run.elapsed_ms,
} for run in runs]
st.bar_chart(timing_rows, x="Запуск", y="Миллисекунды")
st.caption("Фактическое локальное wall-time получения битов. Это не скорость аппаратного QPU.")

st.subheader("Исходные данные")
left, right = st.columns(2)
with left:
    st.download_button(
        "Скачать TXT", export_txt(runs).encode("utf-8"),
        file_name="bits.txt", mime="text/plain; charset=utf-8",
    )
with right:
    st.download_button(
        "Скачать CSV", export_csv(runs).encode("utf-8-sig"),
        file_name="results.csv", mime="text/csv; charset=utf-8",
    )
st.caption("Экспорт включает все запуски, все биты, режим, источник, время и seed, где применимо.")
