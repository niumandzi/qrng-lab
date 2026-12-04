"""Build the QRNG Lab slides from the recorded measurements in results.json."""

import json
from math import ceil, comb, floor
from pathlib import Path

from reportlab import rl_config
from reportlab.graphics import renderPDF
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing
from reportlab.graphics.widgets.markers import makeMarker
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT = 960, 540
PAPER, INK, SLATE = "#F1F7F6", "#102532", "#324758"
NIGHT, WHITE, MUTED = "#081422", "#F4FAF9", "#C5DBDD"
TEAL, MINT, RULE = "#08796D", "#64E6C7", "#B9D0CD"
COLORS = (TEAL, "#BA530E", "#3864B0", "#8B4296")
MARKERS = ("FilledCircle", "FilledDiamond", "FilledSquare", "FilledTriangle")


def fonts():
    families = [
        (Path("/System/Library/Fonts/Supplemental"), "Arial", "Arial Bold"),
        (Path("C:/Windows/Fonts"), "arial", "arialbd"),
        (Path("/usr/share/fonts/truetype/liberation2"), "LiberationSans-Regular", "LiberationSans-Bold"),
        (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans", "DejaVuSans-Bold"),
    ]
    for directory, regular, bold in families:
        if (directory / (regular + ".ttf")).exists():
            for alias, face in [("Body", regular), ("Bold", bold)]:
                pdfmetrics.registerFont(TTFont(alias, str(directory / (face + ".ttf"))))
            return
    raise RuntimeError("Install Arial or Liberation Sans to build the slides.")


def number(n):
    return f"{n:,}".replace(",", " ")


def decimal(value, digits):
    return f"{value:.{digits}f}".replace(".", ",")


def balance_p_value(ones, total):
    """Two-sided exact test under P(1) = 1/2, using the symmetry of the two tails."""
    smaller_count = min(ones, total - ones)
    tail = sum(comb(total, k) for k in range(smaller_count + 1))
    return min(1.0, 2 * tail / (2 ** total))


def label(c, x, y, value, size, color=INK, bold=False, *, width=None, right=False):
    font = "Bold" if bold else "Body"
    lines = simpleSplit(value, font, size, width) if width else [value]
    c.setFillColor(HexColor(color))
    c.setFont(font, size)
    draw = c.drawRightString if right else c.drawString
    for line in lines:
        length = pdfmetrics.stringWidth(line, font, size)
        if length > (x if right else WIDTH - x) or y > HEIGHT - 5:
            raise ValueError(f"Text outside slide: {line}")
        draw(x, HEIGHT - y, line)
        y += size * 1.26


def block(c, x, y, w, h, color):
    c.setFillColor(HexColor(color))
    c.rect(x, HEIGHT - y - h, w, h, fill=1, stroke=0)


def slide(c, title, subtitle="", *, dark=False):
    block(c, 0, 0, WIDTH, HEIGHT, NIGHT if dark else PAPER)
    label(c, 54, 82, title, 37, WHITE if dark else INK, True)
    if subtitle:
        label(c, 55, 125, subtitle, 20, MUTED if dark else SLATE)


def cover(c):
    block(c, 0, 0, WIDTH, HEIGHT, "#06131F")
    c.drawImage(str(HERE / "qubit.jpg"), 489, 0, width=471, height=540)
    block(c, 55, 152, 52, 4, MINT)
    label(c, 52, 244, "QRNG Lab", 68, WHITE, True)
    label(c, 55, 303, "Сравнение источников", 29, MUTED)
    label(c, 55, 338, "случайных битов", 29, MUTED)
    label(c, 55, 474, "Streamlit и Qiskit Aer", 16, MINT)


def hypotheses(c):
    slide(c, "Повторится ли последовательность битов?")
    label(c, 55, 164, "01010101", 42, TEAL, True)
    label(c, 287, 142, "Чередуем нули и единицы. Их поровну, а следующий бит мы знаем заранее.", 21, SLATE, width=590)
    for x, title, body in [
        (55, "Гипотеза 1. Симулятор Aer",
         "Если повторить запуск с тем же начальным числом (seed), совпадут все 1 024 бита."),
        (500, "Гипотеза 2. Процессор IBM",
         "Если дважды запустить схему на одном физическом кубите, из 1 024 бит совпадут примерно 512."),
    ]:
        block(c, x, 219, 405, 1.5, "#9DBFBA")
        label(c, x, 261, title, 24, INK, True)
        label(c, x, 305, body, 21, SLATE, width=404)
    block(c, 55, 428, 850, 60, INK)
    label(c, 71, 465, "После вентиля Адамара (H) в обоих опытах ожидаем около 50% единиц.", 19, WHITE, True)


def method(c, sources):
    slide(c, "Как мы сравнивали источники",
          "Сначала посчитали единицы, затем повторили опыт и сравнили биты по позициям")
    block(c, 55, 161, 265, 248, INK)
    label(c, 75, 197, "Для каждого источника", 16, MUTED, True)
    label(c, 75, 252, "1 024 бита", 37, WHITE, True)
    label(c, 75, 285, "в каждом прогоне", 16, MUTED)
    label(c, 75, 332, "3 прогона", 28, MINT, True)
    label(c, 75, 368, "Для random и Aer задали seed 73, 74 и 75.", 16, MUTED, width=220)
    row = 249 / len(sources)
    for i, source in enumerate(sources):
        y = 161 + i * row
        block(c, 360, y, 545, 1, RULE)
        label(c, 360, y + row / 2 + 6, source["name"], 21, INK, True)
        label(c, 541, y + row / 2 - 5, source["description"], 16, SLATE, width=366)
    block(c, 55, 432, 850, 1, RULE)
    label(c, 55, 471, "Для контроля в Aer измерили кубит в исходном состоянии без вентиля H.", 19, INK, True)


def control(c):
    slide(c, "Как вентиль H меняет результат",
          "В первом прогоне Aer мы провели по 1 024 измерения с H и без него", dark=True)
    c.drawImage(str(HERE / "aer.png"), 0, 0, width=960, height=390)


def chart(c, sources):
    data = [[(i, 100 * k / s["shots"]) for i, k in enumerate(s["ones"], 1)] for s in sources]
    values = [y for series in data for _, y in series]
    slide(c, "Сравнение источников",
          f"За три прогона доля единиц менялась от {decimal(min(values), 1)}% до {decimal(max(values), 1)}%")
    label(c, 55, 167, "Доля единиц по прогонам", 19, INK, True)
    label(c, 631, 167, "Серии и корреляция", 19, INK, True)
    plot = LinePlot()
    plot.x, plot.y, plot.width, plot.height = 47, 33, 438, 175
    plot.data = data + [[(1, 50), (3, 50)]]
    plot.xValueAxis.valueMin, plot.xValueAxis.valueMax = 1, 3
    plot.xValueAxis.valueSteps = [1, 2, 3]
    plot.xValueAxis.labelTextFormat = lambda x: f"Прогон {int(x)}"
    axis = plot.yValueAxis
    axis.valueMin = min(46, 2 * floor(min(values) / 2))
    axis.valueMax = max(54, 2 * ceil(max(values) / 2))
    axis.valueStep = max(2, ceil((axis.valueMax - axis.valueMin) / 5))
    axis.labelTextFormat = "%d%%"
    axis.visibleGrid = True
    axis.gridStrokeColor = HexColor("#C8DCDA")
    for axis in (plot.xValueAxis, plot.yValueAxis):
        axis.labels.fontName, axis.labels.fontSize = "Body", 13
        axis.labels.fillColor = HexColor(SLATE)
        axis.strokeColor = HexColor(RULE)
        axis.visibleTicks = False
    x = 55
    for i, source in enumerate(sources):
        style = plot.lines[i]
        style.strokeColor, style.strokeWidth = HexColor(COLORS[i]), 1.8
        style.symbol = makeMarker(MARKERS[i])
        style.symbol.size = 7
        style.symbol.fillColor = style.symbol.strokeColor = style.strokeColor
        name = source["name"].removeprefix("Python ")
        block(c, x, 189, 14, 4, COLORS[i])
        label(c, x + 20, 196, name, 14, SLATE)
        x += 41 + pdfmetrics.stringWidth(name, "Body", 14)
    plot.lines[len(data)].strokeColor = HexColor("#718891")
    plot.lines[len(data)].strokeDashArray = [4, 3]
    plot.lines[len(data)].symbol = None
    drawing = Drawing(535, 225)
    drawing.add(plot)
    renderPDF.draw(drawing, c, 61, HEIGHT - 435)
    block(c, 606, 151, 1, 270, RULE)
    label(c, 631, 210, "Источник", 14, SLATE, True)
    label(c, 813, 210, "Серия", 14, SLATE, True, right=True)
    label(c, 905, 210, "Макс. |r|", 14, SLATE, True, right=True)
    for i, source in enumerate(sources):
        y = 222 + 36 * i
        block(c, 631, y, 274, 1, RULE)
        runs, corr = source.get("longest_runs"), source.get("lag1")
        span = f"{min(runs)}–{max(runs)}" if runs else "н/д"
        largest = decimal(max(map(abs, corr)), 3) if corr else "н/д"
        label(c, 631, y + 24, source["name"].removeprefix("Python "), 16)
        label(c, 813, y + 24, span, 16, right=True)
        label(c, 905, y + 24, largest, 16, right=True)
    label(c, 631, 385, "Для каждого прогона нашли самую длинную серию одинаковых битов и корреляцию соседних битов r.", 14, SLATE, width=277)
    block(c, 55, 443, 850, 1, RULE)
    label(c, 55, 485, "Без вентиля H в Aer все 3 072 измерения дали ноль.", 20, TEAL, True)


def conclusions(c, sources):
    slide(c, "В Aer совпали все 3 072 бита",
          "Для random и Aer мы повторили прогоны с теми же seed. У secrets задать seed нельзя",
          dark=True)
    columns = [55, 400, 565, 702, 905]
    headings = ["Источник", "Единиц", "Доля единиц", "p-значение", "Совпадения"]
    for i, heading in enumerate(headings):
        label(c, columns[i], 180, heading, 17, MUTED, True, right=i > 0)
    row = 181 / len(sources)
    deviations = []
    for j, source in enumerate(sources):
        y = 197 + row * j
        block(c, 55, y, 850, 1, "#335765")
        total = source["shots"] * len(source["ones"])
        ones = sum(source["ones"])
        matches = source.get("matches")
        repeated = f"{number(sum(matches))} из {number(total)}" if matches else "н/д"
        p = balance_p_value(ones, total)
        if p < 0.05:
            deviations.append(source["name"])
        values = [source["name"], f"{number(ones)} из {number(total)}",
                  decimal(100 * ones / total, 2) + "%", decimal(p, 3) if p >= 0.001 else "< 0,001", repeated]
        highlight = source["name"] == "Qiskit Aer"
        for i, value in enumerate(values):
            label(c, columns[i], y + row / 2 + 7, value, 20, MINT if highlight else WHITE,
                  highlight or i == 0, right=i > 0)
    block(c, 55, 378, 850, 1, "#335765")
    if deviations:
        finding = "Значимое отклонение от 50% при p < 0,05 у " + ", ".join(deviations) + "."
    else:
        finding = "Точный биномиальный тест не выявил значимых отклонений от 50% при пороге 0,05."
    label(c, 55, 417, finding, 17, MUTED, width=850)
    label(c, 55, 483, "По доле единиц нельзя понять, удастся ли предсказать следующий бит.", 21, WHITE, True)


def main():
    fonts()
    rl_config.useA85 = False
    sources = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    if not 1 <= len(sources) <= len(COLORS):
        raise ValueError("This page layout supports up to four sources.")
    for source in sources:
        if len(source["ones"]) != 3 or source["shots"] != 1024:
            raise ValueError("Use three 1024-shot runs per source for this comparison.")
        for key in ("ones", "matches"):
            counts = source.get(key)
            if counts is not None and (len(counts) != 3 or any(n < 0 or n > 1024 for n in counts)):
                raise ValueError(f"Invalid {key} for {source['name']}")
    canvas = Canvas(str(HERE.parent / "QRNG-Lab.pdf"), pagesize=(WIDTH, HEIGHT))
    canvas.setTitle("QRNG Lab")
    canvas.setAuthor("Cpp-Gleb")
    canvas.setCreator("QRNG Lab")
    canvas.setSubject("Сравнение источников случайных битов")
    for render, args in [
        (cover, ()), (hypotheses, ()), (method, (sources,)),
        (control, ()), (chart, (sources,)), (conclusions, (sources,)),
    ]:
        render(canvas, *args)
        canvas.showPage()
    canvas.save()


if __name__ == "__main__":
    main()
