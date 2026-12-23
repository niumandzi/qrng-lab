"""Interactive comparison of two classical sources, Aer and IBM Quantum."""

from collections import defaultdict
import json
from math import ceil, sqrt

import streamlit as st

import hardware
from experiment import (
    MAX_BASE_SEED, MAX_BITS, MAX_REPEATS, QPU_DIR, Run, export_csv, export_txt,
    generate_comparison, hardware_runs, summarize,
)

LIVE = "IBM Quantum"
REPLAY = "Запись IBM"
LOCAL = "Только локально"
NAMES = {"random": "Python random", "secrets": "Python secrets",
         "aer": "Qiskit Aer", "ibm": "IBM Quantum"}
DETAILS = {
    "random": "Алгоритм вычисляет биты из начального числа (seed). С тем же seed последовательность повторится.",
    "secrets": "Python запрашивает случайные биты у операционной системы. Поле seed на них не влияет.",
    "aer": "Компьютер моделирует идеальный кубит и выбирает исходы с рассчитанными вероятностями.",
    "ibm": "Каждая клетка показывает одно измерение физического кубита на процессоре IBM.",
}


def percent(ones: int, total: int) -> str:
    return f"{100 * ones / total:.2f}%".replace(".", ",")


def explain_measurements(totals, total, hadamard):
    aer = totals["aer"]
    ibm = totals.get("ibm")
    if hadamard:
        st.subheader("Почему результат может отличаться от 50%?")
        st.write(f"В симуляции Aer единица выпала в **{percent(aer, total)}** измерений "
                 f"({aer} из {total}).")
        if ibm is not None:
            diff = abs(ibm - aer)
            gap = f"{100 * diff / total:.2f}".replace(".", ",")
            comparison = (f"Разница между IBM и Aer — {gap} п.п."
                          if diff else "Доли совпали. Порядок битов при этом может отличаться.")
            st.write(f"На процессоре IBM единица выпала в **{percent(ibm, total)}** измерений "
                     f"({ibm} из {total}). {comparison}")
        st.write(
            "Перед каждым измерением кубит снова готовят в состоянии |0⟩. "
            "Вентиль Адамара (H) переводит его в суперпозицию. В идеальной схеме шансы получить "
            "0 и 1 равны, как при броске честной монеты. "
            f"Ожидаемое число единиц в вашем опыте — **{total / 2:g} из {total}**. "
            "В отдельной серии один исход может выпасть чаще другого."
        )
        with st.expander("Откуда берётся вероятность ½?"):
            st.latex(r"H|0\rangle = \frac{|0\rangle + |1\rangle}{\sqrt{2}}")
            st.write("У обоих исходов амплитуда равна 1/√2. Вероятность равна квадрату модуля "
                     "амплитуды, поэтому для каждого исхода получаем ½. "
                     f"Для N = {total} независимых измерений стандартное отклонение числа единиц "
                     f"составляет √(N/4) ≈ {sqrt(total / 4):.1f}.")
    else:
        st.subheader("Откуда взялись единицы без H?" if ibm else "Почему Aer выдал только нули?")
        st.write("Без вентиля H кубит измеряют сразу после подготовки в состоянии |0⟩. "
                 f"В идеальной схеме результат всегда равен нулю. В Aer число нулей — {total} из {total}.")
        if ibm:
            st.write(f"На процессоре IBM единица появилась в **{ibm} из {total}** измерений "
                     f"({percent(ibm, total)}). На мозаике IBM эти измерения отмечены тёмным цветом. "
                     "Кубит могли неточно подготовить или неверно считать его состояние. "
                     "По этим данным нельзя отделить одну причину от другой.")
        elif ibm == 0:
            st.write("На процессоре IBM тоже получились только нули. В этой серии ошибок не видно, "
                     "хотя в следующей они могут появиться.")
    st.write("**А что происходит в Python?** Генераторы random и secrets работают без кубита. "
             "Переключатель H на них не влияет. Даже если доля единиц похожа у всех источников, "
             "по одному этому числу нельзя судить о предсказуемости следующего бита.")


def bit_map(runs: list[Run]) -> None:
    # Each strip shows a complete run in shot order. Leave padding white.
    n = len(runs[0].bits)
    width = min(n, ceil(sqrt(n * len(runs) * 1.4)))
    height = ceil(n / width)
    strips = []
    for run in runs:
        marks = "".join(
            f"M{i % width} {i // width}h1v1h-1z" for i, bit in enumerate(run.bits) if bit == "1"
        )
        strips.append(
            f'<g transform="translate(0 {(run.number - 1) * (height + 1)})">'
            f'<rect width="{width}" height="{height}" fill="#dce9f2"/>'
            f'<rect x="{n % width or width}" y="{height - 1}" width="{width}" height="1" fill="white"/>'
            f'<path fill="#086e65" d="{marks}"/></g>'
        )
    rows = len(runs) * (height + 1) - 1
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {rows}" '
           f'shape-rendering="crispEdges">{"".join(strips)}</svg>')
    ones = ", ".join(str(run.bits.count("1")) for run in runs)
    st.image(svg, width="stretch", alt=f"Число единиц по прогонам — {ones}")
    st.caption(f"Единиц по прогонам · {ones}")


def run_experiment(mode, count, repeats, hadamard, seed, record, pending):
    with st.status("Получаем измерения", expanded=True) as progress:
        if mode == LIVE:
            service = hardware.connect()
            if pending:
                job, record = hardware.resume(service, pending.stem)
                count, repeats = record["shots"], record.get("repeats", 3)
                hadamard = record.get("modes", hardware.MODES)[0] == "H"
            else:
                job, record = hardware.submit(service, count, repeats, ("H" if hadamard else "control",))
            st.write(f"IBM · {record['backend']} · кубит {record['qubit']} · задача {job.job_id()}")
        saved = st.session_state.get("waiting")
        if pending and saved and saved[0] == pending.stem:
            runs = saved[1].copy()
        else:
            runs = generate_comparison(count, repeats, hadamard=hadamard, base_seed=seed)
            if mode == LIVE:
                st.session_state.waiting = (record["job_id"], runs.copy())
        st.write("Python random, Python secrets и Qiskit Aer готовы.")
        if mode == LIVE:
            st.write("Ждём ответ IBM. Время в очереди зависит от загрузки устройства.")
            record = hardware.collect(job, record)
            st.session_state.pop("waiting", None)
        if mode != LOCAL:
            measured = hardware_runs(record, hadamard)
            if len(measured) != repeats or len(measured[0].bits) != count:
                raise ValueError("IBM and local sample sizes differ")
            runs.extend(measured)
        progress.update(label="Готово", state="complete", expanded=False)
    return runs, record, mode, hadamard


def show_results(result):
    runs, data, mode, hadamard = result
    groups = defaultdict(list)
    for run in runs:
        groups[run.source].append(run)
    totals = {src: sum(r.bits.count("1") for r in group) for src, group in groups.items()}
    count, repeats = len(runs[0].bits), len(groups["aer"])
    total = count * repeats
    scheme = "с H" if hadamard else "без H"
    st.subheader(f"Результаты опыта {scheme}")
    st.caption(f"{mode} · {repeats} × {count} бит на источник. "
               "Здесь останутся результаты последнего опыта, пока вы не запустите следующий.")
    if data:
        origin = "Из архива" if mode == REPLAY else "Получено от IBM"
        st.caption(f"{origin} · {data['backend']} · кубит {data['qubit']} · "
                   f"{data['timestamps']['finished']} · Job ID {data['job_id']}")
    st.write("Процент над каждой мозаикой показывает, как часто выпадала единица. "
             "Тёмная клетка означает 1, светлая — 0. Каждая полоса соответствует одному прогону.")
    for column, (src, group) in zip(st.columns(len(groups)), groups.items()):
        with column.container(border=True):
            st.metric(NAMES[src], percent(totals[src], total))
            st.caption(f"Единицы · {totals[src]}  /  Нули · {total - totals[src]}")
            bit_map(group)
            st.caption(DETAILS[src])

    explain_measurements(totals, total, hadamard)
    st.caption(f"Начальный seed для random — {runs[0].seed}, "
               f"для Aer — {groups['aer'][0].seed if groups['aer'][0].seed is not None else 'автоматический'}. "
               "Если вы указали seed, в каждом следующем прогоне он увеличивается на один.")

    previous = st.session_state.get("previous")
    if previous:
        old_runs, _, old_mode, old_h = previous
        old = defaultdict(list)
        for r in old_runs:
            old[r.source].append(r.bits)
        st.subheader("Что изменилось с прошлого запуска?")
        if old_h != hadamard:
            source = "ibm" if "ibm" in old and data else "aer"
            before_bits = "".join(old[source])
            before_share = percent(before_bits.count("1"), len(before_bits))
            after_share = percent(totals[source], total)
            st.write(f"Вы {'включили' if hadamard else 'выключили'} вентиль H. "
                     f"В прошлом опыте доля единиц в {NAMES[source]} составила **{before_share}**, "
                     f"в текущем — **{after_share}**.")
        st.caption(f"Предыдущий опыт · {old_mode} · {'с H' if old_h else 'без H'} · "
                   f"{len(old['aer'])} × {len(old_runs[0].bits)} бит. "
                   "«Биты совпали» означает, что во всех прогонах повторилась вся последовательность.")
        comparison = []
        for src, group in groups.items():
            if src in old:
                before = 100 * "".join(old[src]).count("1") / sum(map(len, old[src]))
                after = 100 * totals[src] / total
                comparison.append({"Источник": NAMES[src], "Было, %": round(before, 2),
                                   "Стало, %": round(after, 2), "Разница, п.п.": round(after - before, 2),
                                   "Биты совпали": "Да" if old[src] == [r.bits for r in group] else "Нет"})
        st.dataframe(comparison, hide_index=True, width="stretch")

    st.subheader("Сравнение прогонов")
    rows = []
    for run in runs:
        stats = summarize(run.bits)
        rows.append({
            "Запуск": f"{NAMES[run.source]} №{run.number}",
            "Нули": stats.zeros,
            "Единицы": stats.ones,
            "Доля единиц, %": 100 * stats.ones / count,
            "Макс. серия": stats.longest_streak,
            "Корреляция соседей": stats.lag1_correlation,
        })
    notes = {
        "Доля единиц, %": "Каждый столбец показывает один прогон. Например, если из 100 бит "
                           "единица выпала 53 раза, высота столбца составит 53%.",
        "Макс. серия": "Сколько одинаковых битов подряд выдал источник? В 00001111 самая длинная серия равна 4, "
                       "в 01010101 — 1. Единиц в обоих случаях поровну.",
        "Корреляция соседей": "Есть ли связь между соседними битами? "
                              "Положительная корреляция указывает на склонность к повторению, отрицательная — к чередованию. "
                              "Если все биты одинаковы, корреляцию вычислить нельзя. Для такого прогона столбца нет.",
    }
    metric = st.segmented_control("Показатель", list(notes), default="Доля единиц, %",
                                  required=True, label_visibility="collapsed")
    st.caption(notes[metric])
    st.bar_chart(rows, x="Запуск", y=metric, color="#08796D", sort=False, height=260)
    st.dataframe(rows, hide_index=True, width="stretch", column_config={
        "Доля единиц, %": st.column_config.NumberColumn(format="%.2f"),
        "Корреляция соседей": st.column_config.NumberColumn(format="%.4f"),
    })

    st.subheader("Исходные данные")
    cols = st.columns(3 if data else 2)
    cols[0].download_button("Скачать TXT", export_txt(runs).encode("utf-8"),
                            file_name="bits.txt", mime="text/plain; charset=utf-8")
    cols[1].download_button("Скачать CSV", export_csv(runs).encode("utf-8-sig"),
                            file_name="results.csv", mime="text/csv; charset=utf-8")
    if data:
        cols[2].download_button("Задача IBM · JSON", json.dumps(data, indent=2),
                                file_name=f"{data['job_id']}.json", mime="application/json")
    st.caption("TXT и CSV содержат все биты показанных прогонов в исходном порядке.")


st.set_page_config(page_title="QRNG Lab", page_icon="⚛️", layout="wide")
st.title("QRNG Lab")
st.write("Как получить случайный бит? Сравните два генератора Python с измерениями идеального и реального кубита.")
busy = st.session_state.get("running", False)
mode = st.segmented_control("Источник измерений", [LIVE, REPLAY, LOCAL],
                            default=LOCAL if st.query_params.get("demo") == "0" else LIVE,
                            required=True, disabled=busy, key="mode")
record = None
pending = None
if mode == REPLAY:
    paths = sorted(QPU_DIR.glob("*.json"), reverse=True)
    if paths:
        path = st.selectbox("Сохранённая задача IBM", paths, format_func=lambda p: p.stem)
        try:
            record = json.loads(path.read_text())
            modes = tuple(dict.fromkeys(sample["mode"] for sample in record["samples"]))
            for name in modes:
                hardware_runs(record, name == "H")
        except (OSError, ValueError, KeyError, TypeError):
            st.error("Файл IBM повреждён или содержит неполную выборку.")
            st.stop()
    else:
        st.warning("В папке qpu/ нет сохранённых результатов IBM.")
        st.stop()
elif mode == LIVE:
    pending = next(QPU_DIR.glob("*.pending"), None)
    if pending:
        record = json.loads(pending.read_text())
        modes = (record.get("modes", hardware.MODES)[0],)
        st.info(f"Ожидает получения задача {pending.stem}. Продолжите её без повторной отправки.")

with st.container(border=True):
    a, b, c, d = st.columns([1, 1, 1, 1], vertical_alignment="center")
    if record:
        count = record["shots"]
        repeats = record.get("repeats", 3)
        a.metric("Бит за прогон", count)
        b.metric("Прогонов", repeats)
    else:
        count = a.number_input("Бит за прогон", 32, MAX_BITS, 1024, 32, key="sample_size", disabled=busy)
        repeats = b.number_input("Прогонов", 1, MAX_REPEATS, 3, 1, key="repeats", disabled=busy)
    raw = c.text_input("Seed для random и Aer", placeholder="Случайный", key="seed", disabled=busy or pending is not None)
    if record and len(modes) == 1:
        hadamard = modes[0] == "H"
        d.write("С вентилем H" if hadamard else "Без вентиля H")
    else:
        hadamard = d.toggle("Вентиль Адамара H", value=True, key="demo_hadamard", disabled=busy)
    seed = int(raw) if raw.isdecimal() and len(raw) <= 10 else None
    if pending:
        raw = ""
        seed = None
    invalid = bool(raw) and (seed is None or seed > MAX_BASE_SEED)
    if invalid:
        st.error(f"Укажите целое число от 0 до {MAX_BASE_SEED} или оставьте seed пустым.")
    left, right = st.columns([1, 3], vertical_alignment="center")
    left.code("|0⟩ ── H ── M" if hadamard else "|0⟩ ────── M", language=None)
    if mode == LIVE and not pending:
        estimate = hardware.estimated_seconds(count, repeats)
        if estimate > hardware.MAX_SECONDS:
            invalid = True
            right.error("Оценка превышает 10 с QPU. Уменьшите число бит или прогонов.")
        else:
            right.write(f"Один старт · {count * repeats} бит на источник · примерно {estimate:.1f} с QPU. "
                        "Лимит задачи 10 с. Очередь может увеличить время ожидания.")
    elif mode == REPLAY:
        right.write("Локальные данные генерируются заново. Измерения IBM берутся из файла без расхода квоты.")
    elif mode == LOCAL:
        right.write("Три локальных источника без подключения к IBM.")
    action = "Получить результат IBM" if pending else "Старт"
    if st.button(action, type="primary", key="generate", width="stretch", disabled=invalid or busy):
        st.session_state.running = True
        st.rerun()

if busy:
    try:
        result = run_experiment(mode, count, repeats, hadamard, seed, record, pending)
    except Exception as exc:
        st.session_state.failure = type(exc).__name__
    else:
        st.session_state.previous = st.session_state.get("result")
        st.session_state.result = result
        st.session_state.pop("failure", None)
    finally:
        st.session_state.running = False
    st.rerun()

if "failure" in st.session_state:
    st.error(f"Опыт не завершён ({st.session_state.failure}). "
             "Проверьте доступ к IBM, квоту Open Plan и статус задачи в Workloads. "
             "Предыдущие результаты сохранены.")
if "result" in st.session_state:
    show_results(st.session_state.result)
else:
    st.subheader("Что меняет вентиль H?")
    st.write("Сначала запустите схему с H. Затем выключите H и нажмите «Старт» ещё раз. "
             "В идеальной схеме доля единиц изменится примерно с 50% до нуля. "
             "Посмотрите, как изменятся мозаики и доля единиц у каждого источника.")
    st.caption("Пустой seed даёт новые выборки. Задайте одинаковый seed, чтобы воспроизвести random "
               "и Aer при одинаковых параметрах. Чтобы посмотреть сохранённые измерения без расхода квоты, выберите «Запись IBM».")
