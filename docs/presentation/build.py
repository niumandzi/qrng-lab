"""Build the QRNG Lab PDF offline from ordered, one-bit measurements."""

import json
from itertools import groupby
from math import ceil, comb, floor, sqrt
from pathlib import Path

from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

HERE = Path(__file__).resolve().parent
W, H = 960, 540
INK, TEXT, PAPER = "#0A2030", "#354F5E", "#F5F9F8"
NIGHT, WHITE, MUTED = "#06131F", "#F7FCFB", "#B6CDCF"
TEAL, MINT, AMBER = "#00796C", "#58E8BF", "#FFB568"
HAIR, ZERO = "#C4D8D6", "#37576B"
PALETTE = ("#4F5DA8", "#BF531F", "#008474", "#9E357D", "#485F6E")


def number(n):
    return f"{n:,}".replace(",", " ")


def dec(v, digits=2):
    return f"{v:.{digits}f}".replace(".", ",")


def same(a, b):
    return sum(i == j for i, j in zip(a, b, strict=True))


def stats(bits):
    longest = max(len(list(g)) for _, g in groupby(bits))
    a, b = bits[:-1], bits[1:]
    x, y = a.count("1"), b.count("1")
    n = len(a)
    denominator = sqrt(x * y * (n-x) * (n-y))
    both = sum(i == j == "1" for i, j in zip(a, b))
    return longest, (both*n - x*y) / denominator if denominator else None


def label(c, x, y, text, size, color=INK, bold=False, align="left", limit=None):
    font = "Bold" if bold else "Regular"
    length = pdfmetrics.stringWidth(text, font, size)
    left = x - length * {"left": 0, "right": 1, "center": .5}[align]
    if left < 0 or left + length > W or y > H-3 or (limit and length > limit):
        raise ValueError(f"{text} does not fit ({length:.1f} pt at {x}, {y})")
    c.setFillColor(HexColor(color))
    c.setFont(font, size)
    c.drawString(left, H-y, text)


def rect(c, x, y, w, h, color):
    c.setFillColor(HexColor(color))
    c.rect(x, H-y-h, w, h, stroke=0, fill=1)


def line(c, x, y, xx, yy, color, weight=1):
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(weight)
    c.line(x, H-y, xx, H-yy)


def page(c, title, subtitle="", dark=False):
    rect(c, 0, 0, W, H, NIGHT if dark else PAPER)
    label(c, 51, 74, title, 38, WHITE if dark else INK, True, limit=862)
    if subtitle:
        label(c, 53, 114, subtitle, 19, MUTED if dark else TEXT, limit=855)


def cover(c):
    # The opening slide keeps the original faces, coordinates and illustration.
    folder = Path("/System/Library/Fonts/Supplemental")
    faces = [folder / "Arial.ttf", folder / "Arial Bold.ttf"]
    if not all(p.is_file() for p in faces):
        faces = [Path("C:/Windows/Fonts") / f for f in ("arial.ttf", "arialbd.ttf")]
    regular, bold = "Regular", "Bold"
    if all(p.is_file() for p in faces):
        regular, bold = "CoverText", "CoverTitle"
        for font, path in zip((regular, bold), faces):
            pdfmetrics.registerFont(TTFont(font, str(path)))
    rect(c, 0, 0, W, H, NIGHT)
    c.drawImage(str(HERE / "qubit.jpg"), 489, 0, width=471, height=540)
    rect(c, 55, 152, 52, 4, "#64E6C7")
    for x, y, text, font, size, color in [
        (52, 244, "QRNG Lab", bold, 68, "#F4FAF9"),
        (55, 303, "Сравнение источников", regular, 29, "#C5DBDD"),
        (55, 338, "случайных битов", regular, 29, "#C5DBDD"),
        (55, 474, "Streamlit и Qiskit Aer", regular, 16, "#64E6C7"),
    ]:
        c.setFont(font, size)
        c.setFillColor(HexColor(color))
        c.drawString(x, H-y, text)


def hypotheses(c):
    page(c, "Гипотезы")
    # Keep the entire computer in frame within the portrait crop.
    c.saveState()
    clip = c.beginPath()
    clip.rect(518, 0, W-518, H)
    c.clipPath(clip, stroke=0)
    c.drawImage(str(HERE / "ibm-one.jpg"), 739 - 654*H/888, 0, width=1280*H/888, height=H)
    c.restoreState()
    label(c, 53, 120, "В ряду 01010101 нулей и единиц поровну,", 19.5, TEXT, limit=433)
    label(c, 53, 146, "хотя следующий бит легко угадать.", 19.5, TEXT, limit=433)
    for y, title, lines in [
        (211, "Доля единиц", (
            "После вентиля Адамара (H) ожидаем",
            "около 50% единиц. Без H симулятор Aer",
            "выдаст только нули, а на процессоре IBM",
            "возможны редкие единицы.",
        )),
        (375, "Повторный запуск", (
            "Если сохранить начальное число (seed),",
            "random и Aer повторят все 1 024 бита.",
            "Для secrets и для IBM с H ожидаем",
            "около 512 совпадений из 1 024.",
        )),
    ]:
        label(c, 53, y, title, 26, TEAL, True, limit=433)
        for i, t in enumerate(lines):
            label(c, 53, y+36+26*i, t, 19.5, TEXT, limit=438)
    label(c, 739, 521, "IBM Research, CC BY 2.0, фрагмент", 10.5, WHITE, align="center")
    c.linkURL("https://commons.wikimedia.org/wiki/File:IBM_Q_system_(Fraunhofer_2).jpg",
              (636, 13, 726, 31), relative=0, thickness=0)
    c.linkURL("https://creativecommons.org/licenses/by/2.0/",
              (726, 13, 848, 31), relative=0, thickness=0)


def circuit(c, y, gate):
    # Computational basis ket. The right angle uses two strokes because Onest
    # lacks U+27E9. The rest of the diagram remains selectable text.
    label(c, 53, y+7, "|0", 21, WHITE)
    line(c, 74, y-11, 80, y-1, WHITE, 1.5)
    line(c, 80, y-1, 74, y+9, WHITE, 1.5)
    line(c, 94, y, 191, y, "#7199A5", 1.5)
    if gate:
        rect(c, 119, y-17, 34, 34, "#1C3C47")
        label(c, 136, y+7, "H", 20, MINT, True, "center")
    rect(c, 191, y-17, 125, 34, "#1C3C47")
    label(c, 253.5, y+5, "Измерение", 16, WHITE, align="center")


def mosaic(c, bits, x, y, size, control):
    """32 by 32 binary heat map in acquisition order. Ring rare control ones."""
    step = size / 32
    for bit, color in (("0", ZERO), ("1", AMBER if control else MINT)):
        cells = c.beginPath()
        for i, b in enumerate(bits):
            if b == bit:
                cells.rect(x+i%32*step, H-y-(i//32+1)*step, step-.6, step-.6)
        c.setFillColor(HexColor(color))
        c.drawPath(cells, fill=1, stroke=0)
    if control and bits.count("1") <= 12:
        for i, b in enumerate(bits):
            if b == "1":
                c.setLineWidth(1.6)
                c.setStrokeColor(HexColor(AMBER))
                c.circle(x+(i%32+.5)*step-.3, H-y-(i//32+.5)*step-.3, 7, fill=0, stroke=1)


def gate_page(c, source):
    page(c, "Вентиль Адамара на процессоре IBM",
         f'{source["backend"]}, кубит № {source["qubit"]}', True)
    label(c, 292, 114, "Job ID  " + source["job"], 15, MUTED, limit=361)
    c.linkURL("https://quantum.cloud.ibm.com/workloads", (290, H-122, 559, H-94), thickness=0)
    for i, (color, text) in enumerate([(ZERO, "0"), (MINT, "1 с H"), (AMBER, "1 без H")]):
        x = (696, 748, 828)[i]
        rect(c, x, 102, 11, 11, color)
        label(c, x+18, 114, text, 15, MUTED)
    for i in range(3):
        label(c, 456+179*i, 158, f"Прогон {i+1}", 16, MUTED, align="center")
    for pos, key in enumerate(("runs", "control")):
        y = 172 + 172*pos
        runs = source[key]
        circuit(c, y+21, pos == 0)
        total = sum(map(len, runs))
        ones = sum(r.count("1") for r in runs)
        accent = MINT if not pos else AMBER if ones else WHITE
        label(c, 50, y+103, dec(100*ones/total) + "%", 55, accent, True, limit=295)
        word = "единиц"
        if ones % 100 not in (11, 12, 13, 14):
            word = {1: "единица", 2: "единицы", 3: "единицы", 4: "единицы"}.get(ones % 10, word)
        label(c, 54, y+137, f"{number(ones)} {word} из {number(total)}", 19, WHITE)
        for i, bits in enumerate(runs):
            mosaic(c, bits, 380+179*i, y, 152, pos == 1)


def binomial_test(n, observed):
    """Equal-tailed prediction limits and exact two-sided test for a fair bit."""
    midpoint = n // 2
    tail_limit = min(observed, n - observed)
    denominator = 1 << n
    cumulative = 0
    boundary = None
    weight = 1
    for i in range(midpoint + 1):
        cumulative += weight
        if boundary is None and 40 * cumulative >= denominator:
            boundary = i
        if i == tail_limit:
            tail = cumulative
        weight = weight * (n - i) // (i + 1)
    return boundary, n - boundary, min(1.0, 2 * tail / denominator)


def balance(c, source):
    bits = "".join(source["runs"])
    n, ones = len(bits), bits.count("1")
    mean = n // 2
    low, high, p = binomial_test(n, ones)
    page(c, "Проверка гипотезы",
         "Предполагаем, что после H измерения независимы, а шансы получить 0 и 1 равны")
    label(c, 53, 181, f"Число единиц в {number(n)} измерениях", 21, INK, True)
    rect(c, 54, 207, 13, 13, "#55C6AD")
    label(c, 78, 219, f"Около 95% опытов дают от {number(low)} до {number(high)} единиц",
          16, TEXT, limit=500)

    # Each bar gives the probability of one integer count. Use a single path
    # per shaded region to avoid gaps between bars in different PDF readers.
    left, right, base = 54, 570, 449
    radius = max(2 * (mean - low), abs(ones - mean) + 10)
    step = (right - left) / (2 * radius + 1)
    peak = comb(n, mean)

    def x(i):
        return (left + right) / 2 + (i - mean) * step

    def y(i):
        return base - 159 * (comb(n, i) / peak)

    for start, stop, color in [(mean-radius, low, "#BACDCE"), (low, high+1, "#55C6AD"),
                               (high+1, mean+radius+1, "#BACDCE")]:
        area = c.beginPath()
        area.moveTo(x(start) - step/2, H-base)
        for i in range(start, stop):
            height = H-y(i)
            area.lineTo(x(i)-step/2, height)
            area.lineTo(x(i)+step/2, height)
        area.lineTo(x(stop)-step/2, H-base)
        area.close()
        c.setFillColor(HexColor(color))
        c.drawPath(area, stroke=0, fill=1)
    line(c, left, base, right, base, "#8AA6A6")
    for tick in (mean-radius, low, mean, high, mean+radius):
        label(c, x(tick), base+25, number(tick), 15,
              TEAL if tick in (low, high) else TEXT, tick in (low, high), "center")

    # Place the labels on opposite sides, even when both counts are close.
    c.setDash(4, 3)
    line(c, x(mean), 264, x(mean), base, "#205F5B", 1.5)
    c.setDash()
    line(c, x(ones), 264, x(ones), base, INK, 2.4)
    side = 1 if ones >= mean else -1
    for index, direction, text, color in [
        (mean, -side, "Среднее  " + number(mean), "#205F5B"),
        (ones, side, "IBM  " + number(ones), INK),
    ]:
        label(c, x(index)+direction*8, 268, text, 16, color, True,
              "left" if direction > 0 else "right")

    label(c, 612, 181, "Точный биномиальный тест", 20, INK, True, limit=303)
    label(c, 609, 275, ("p = " + dec(p, 3)) if p >= .001 else "p < 0,001",
          51, TEAL, True, limit=300)
    label(c, 612, 324, "Уровень значимости 5%", 18, TEXT)
    verdict = (("Данные IBM согласуются", "с гипотезой о равных", "шансах получить 0 и 1.")
               if p >= .05 else
               ("Данные IBM противоречат", "гипотезе о равных шансах", "получить 0 и 1."))
    for i, t in enumerate(verdict):
        label(c, 612, 394+28*i, t, 21, INK, limit=303)


def repetitions(c, data):
    page(c, "Воспроизводимость последовательностей",
         "Сравниваем два прогона схемы с H. Оранжевым выделены различия в первых 16 битах", True)
    aer, ibm = data["aer"], data["ibm"]
    seed_a, seed_b = aer["seeds"][:2]
    pairs = [
        ("Qiskit Aer", f"Оба раза seed {seed_a}", aer["runs"][0], aer["repeat"]),
        ("Qiskit Aer", f"Сначала seed {seed_a}, затем {seed_b}", *aer["runs"][:2]),
        ("IBM Quantum", "Прогоны 1 и 2", *ibm["runs"][:2]),
    ]
    label(c, 54, 174, "Условия", 16, MUTED)
    label(c, 322, 174, "Первые 16 бит", 16, MUTED)
    label(c, 909, 174, "Совпало из 1 024", 16, MUTED, align="right")
    for j, (name, detail, a, b) in enumerate(pairs):
        y = 190 + 104*j
        line(c, 54, y, 909, y, "#284550")
        label(c, 54, y+45, name, 23, WHITE, True)
        label(c, 54, y+73, detail, 16, MUTED, limit=250)
        for i, (u, v) in enumerate(zip(a[:16], b[:16])):
            x = 329 + 22*i + 8*(i//4)
            label(c, x, y+44, u, 24, MUTED, False, "center")
            label(c, x, y+77, v, 24, AMBER if u != v else WHITE, True, "center")
        label(c, 909, y+69, number(same(a, b)), 47, MINT, True, "right")


def compare(c, data):
    page(c, "Сравнение источников", "Для random и Aer повторили запуск с seed 73. У secrets и IBM сравнили прогоны 1 и 2")
    short = {"random": "random", "secrets": "secrets", "aer": "Aer с H", "ibm": "IBM с H"}
    names = [short.get(key, s["name"]) for key, s in data.items()]
    values = [[100*b.count("1")/len(b) for b in s["runs"]] for s in data.values()]
    label(c, 54, 186, "Доля единиц по прогонам", 21, INK, True)
    label(c, 459, 186, "Три прогона по 1 024 бита", 21, INK, True)
    xx = 54
    for name, color in zip(names, PALETTE):
        line(c, xx, 219, xx+16, 219, color, 3.5)
        label(c, xx+22, 224, name, 14, TEXT)
        xx += 39 + pdfmetrics.stringWidth(name, "Regular", 14)
    xs = (102, 254, 406)
    minimum = min(46, 2 * floor(min(map(min, values))/2))
    maximum = max(54, 2 * ceil(max(map(max, values))/2))
    def cy(v):
        return 448 - (v-minimum)*186/(maximum-minimum)
    for tick in range(minimum, maximum+1, 2):
        label(c, 92, cy(tick)+5, f"{tick}%", 14, TEXT, align="right")
        if tick == 50:
            c.setDash(4, 3)
        line(c, xs[0], cy(tick), xs[-1], cy(tick), "#718D90" if tick == 50 else HAIR)
        c.setDash()
    for i, x in enumerate(xs):
        label(c, x, 477, f"Прогон {i+1}", 15, TEXT, align="center")
    for series, color in zip(values, PALETTE):
        for i in (0, 1):
            line(c, xs[i], cy(series[i]), xs[i+1], cy(series[i+1]), color, 2.1)
    for i, (series, color) in enumerate(zip(values, PALETTE)):
        for x, v in zip(xs, series):
            y = cy(v)
            c.setFillColor(HexColor(color))
            if i == 1:
                rect(c, x-4, y-4, 8, 8, color)
            elif i == 2:
                c.saveState()
                c.translate(x,H-y)
                c.rotate(45)
                c.rect(-3.5,-3.5,7,7,fill=1,stroke=0)
                c.restoreState()
            else:
                c.circle(x, H-y, 4 if i == 0 else 3.5, stroke=0, fill=1)
    # "Совпало" uses a real seeded repeat for random and Aer. The two
    # unseeded sources use the first two runs from the same report.
    columns = (459, 641, 722, 808, 909)
    for i, title in enumerate(("Источник", "Единиц", "Серия", "Макс. |r|", "Совпало")):
        label(c, columns[i], 240, title, 14.5, TEXT, True, "right" if i else "left")
    step = 191/len(data)
    for i, s in enumerate(data.values()):
        name = s["name"]
        y = 257+i*step
        line(c, 459, y, 909, y, HAIR)
        longest, correlations = zip(*(stats(b) for b in s["runs"]))
        span = f"{min(longest)}–{max(longest)}"
        r = dec(max(map(abs, correlations)), 3) if None not in correlations else "н/д"
        bits = "".join(s["runs"])
        share = dec(100 * bits.count("1") / len(bits)) + "%"
        matches = same(s["runs"][0], s.get("repeat", s["runs"][1]))
        for j, value in enumerate((name, share, span, r, number(matches))):
            label(c, columns[j], y+step/2+6, value, 16,
                  TEAL if j == 4 else INK, j == 4, "right" if j else "left",
                  limit=(119, 62, 70, 75, 92)[j])
    line(c, 459, 448, 909, 448, HAIR)


def main():
    rl_config.useA85 = False
    for face in ("Regular", "Bold"):
        pdfmetrics.registerFont(TTFont(face, str(HERE / "fonts" / f"Onest-{face}.ttf")))
    data = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    if not {"aer", "random", "secrets", "ibm"}.issubset(data) or len(data) > len(PALETTE):
        raise ValueError("Check number of chart series")
    for key, s in data.items():
        if key in ("random", "aer") and (s["seeds"][0] != 73 or s["repeat"] != s["runs"][0]):
            raise ValueError(f"Check seed 73 repeat for {key}")
        for group in (["runs", "control"] if key in ("aer", "ibm") else ["runs"]):
            if len(s[group]) != 3 or any(len(b)!=1024 or set(b)-set("01") for b in s[group]):
                raise ValueError(f"Bad measurements: {key} {group}")
    c = Canvas(str(HERE.parent/"QRNG-Lab.pdf"), pagesize=(W,H), initialFontName="Regular", pageCompression=1)
    c.setTitle("QRNG Lab")
    c.setAuthor("Cpp-Gleb")
    c.setCreator("QRNG Lab")
    c.setSubject("Биты в симуляторе Qiskit Aer и на процессоре IBM Quantum")
    for build, args in (
        (cover, ()), (hypotheses, ()), (gate_page, (data["ibm"],)),
        (balance, (data["ibm"],)), (repetitions, (data,)), (compare, (data,)),
    ):
        build(c, *args)
        c.showPage()
    c.save()


if __name__ == "__main__":
    main()
