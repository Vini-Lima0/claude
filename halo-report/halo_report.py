#!/usr/bin/env python3
"""Gera um relatório HTML a partir do export do Apple Health (somente dados da HALO).

Uso:  python3 -I halo_report.py caminho/para/exportar.xml saida.html
"""
import html
import json
import statistics as st
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timedelta

SOURCE = "HALO"
FMT = "%Y-%m-%d %H:%M:%S"


def ts(s):
    # "2026-12-13 16:55:00 -0300" -> horário local (naive); o offset é o mesmo em todo o export
    return datetime.strptime(s[:19], FMT)


def load(path):
    hr, hrv, spo2, temp, sleep, workouts = [], [], [], [], [], []
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag == "Record" and el.get("sourceName") == SOURCE:
            t, v = el.get("type"), el.get("value")
            a, b = ts(el.get("startDate")), ts(el.get("endDate"))
            if t.endswith("HeartRate"):
                hr.append((a, float(v)))
            elif t.endswith("HeartRateVariabilityRMSSD"):
                hrv.append((a, float(v)))
            elif t.endswith("OxygenSaturation"):
                spo2.append((a, float(v) * 100))
            elif t.endswith("BodyTemperature"):
                temp.append((a, float(v)))
            elif t.endswith("SleepAnalysis"):
                sleep.append((a, b, v.replace("HKCategoryValueSleepAnalysis", "").replace("Asleep", "")))
            el.clear()
        elif el.tag == "Workout" and el.get("sourceName") == SOURCE:
            stats = {s.get("type"): s for s in el.findall("WorkoutStatistics")}
            hs = next((s for k, s in stats.items() if k.endswith("HeartRate")), None)
            workouts.append({
                "tipo": el.get("workoutActivityType").replace("HKWorkoutActivityType", ""),
                "ini": ts(el.get("startDate")), "fim": ts(el.get("endDate")),
                "min": float(el.get("duration") or 0),
                "fc_med": float(hs.get("average")) if hs is not None and hs.get("average") else None,
                "fc_max": float(hs.get("maximum")) if hs is not None and hs.get("maximum") else None,
            })
            el.clear()
    for lst in (hr, hrv, spo2, temp):
        lst.sort()
    sleep.sort()
    return hr, hrv, spo2, temp, sleep, workouts


# ---------- SVG helpers ----------
W, H = 880, 230
ML, MR, MT, MB = 70, 14, 14, 30


class Axis:
    def __init__(self, t0, t1, y0, y1, h=H):
        self.t0, self.t1, self.y0, self.y1, self.h = t0, t1, y0, y1, h

    def x(self, t):
        return ML + (t - self.t0).total_seconds() / (self.t1 - self.t0).total_seconds() * (W - ML - MR)

    def y(self, v):
        return MT + (1 - (v - self.y0) / (self.y1 - self.y0)) * (self.h - MT - MB)


def frame(ax, yticks, fmt="{:.0f}", unit=""):
    out = []
    for v in yticks:
        y = ax.y(v)
        out.append(f'<line class="grid" x1="{ML}" x2="{W-MR}" y1="{y:.1f}" y2="{y:.1f}"/>')
        out.append(f'<text class="tick" x="{ML-6}" y="{y+4:.1f}" text-anchor="end">{fmt.format(v)}{unit}</text>')
    t = ax.t0.replace(minute=0, second=0)
    if t < ax.t0:
        t += timedelta(hours=1)
    step = 3 if (ax.t1 - ax.t0) > timedelta(hours=20) else 1
    while t <= ax.t1:
        if t.hour % step == 0:
            x = ax.x(t)
            lab = t.strftime("%H:%M") if t.hour else t.strftime("%d/%m")
            out.append(f'<text class="tick" x="{x:.1f}" y="{ax.h-10}" text-anchor="middle">{lab}</text>')
        t += timedelta(hours=1)
    return "".join(out)


def bands(ax, spans, cls):
    return "".join(
        f'<rect class="{cls}" x="{ax.x(max(a, ax.t0)):.1f}" y="{MT}" '
        f'width="{max(ax.x(min(b, ax.t1)) - ax.x(max(a, ax.t0)), 1):.1f}" height="{ax.h-MT-MB}"/>'
        for a, b in spans)


def hit(ax, pts, fmt):
    """Colunas invisíveis por ponto para o tooltip."""
    out = []
    xs = [ax.x(t) for t, _ in pts]
    for i, (t, v) in enumerate(pts):
        lo = (xs[i-1] + xs[i]) / 2 if i else ML
        hi = (xs[i+1] + xs[i]) / 2 if i < len(pts)-1 else W-MR
        tip = html.escape(f"{t:%d/%m %H:%M} · {fmt(v)}")
        out.append(f'<rect class="hit" x="{lo:.1f}" y="{MT}" width="{max(hi-lo,1):.1f}" '
                   f'height="{ax.h-MT-MB}" data-tip="{tip}" data-x="{xs[i]:.1f}" data-y="{ax.y(v):.1f}"/>')
    return "".join(out)


def line(ax, pts, gap=timedelta(minutes=45), dots=False):
    segs, cur = [], []
    for i, p in enumerate(pts):
        if cur and p[0] - cur[-1][0] > gap:
            segs.append(cur); cur = []
        cur.append(p)
    if cur:
        segs.append(cur)
    out = []
    for s in segs:
        if len(s) > 1:
            d = " ".join(f"{'M' if i == 0 else 'L'}{ax.x(t):.1f},{ax.y(v):.1f}" for i, (t, v) in enumerate(s))
            out.append(f'<path class="ln" d="{d}"/>')
    if dots:
        out += [f'<circle class="dot" cx="{ax.x(t):.1f}" cy="{ax.y(v):.1f}" r="3.5"/>' for t, v in pts]
    return "".join(out)


def chart(ax, body, label):
    return (f'<svg viewBox="0 0 {W} {ax.h}" role="img" aria-label="{html.escape(label)}">{body}'
            f'<line class="cross" y1="{MT}" y2="{ax.h-MB}" x1="-9" x2="-9"/>'
            f'<circle class="cdot" r="4.5" cx="-9" cy="-9"/></svg>')


def table(rows, head):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<details><summary>Ver como tabela</summary><div class="tw"><table><tr>{th}</tr>{tr}</table></div></details>'


def hhmm(m):
    m = int(round(m))
    return f"{m//60}h{m%60:02d}"


# ---------- main ----------
def main(src, dst):
    hr, hrv, spo2, temp, sleep, workouts = load(src)
    if not hr:
        sys.exit(f"Nenhum registro da fonte '{SOURCE}' encontrado.")

    t0 = min(hr[0][0], hrv[0][0] if hrv else hr[0][0]).replace(minute=0, second=0)
    t1 = (hr[-1][0] + timedelta(hours=1)).replace(minute=0, second=0)
    w_spans = [(w["ini"], w["fim"]) for w in workouts]

    # --- sono ---
    stage_min = defaultdict(float)
    for a, b, s in sleep:
        stage_min[s] += (b - a).total_seconds() / 60
    asleep = sum(stage_min[k] for k in ("Core", "REM", "Deep"))
    in_bed = (sleep[-1][1] - sleep[0][0]).total_seconds() / 60 if sleep else 0
    s0, s1 = (sleep[0][0], sleep[-1][1]) if sleep else (None, None)

    sleep_hr = [v for t, v in hr if s0 and s0 <= t <= s1]
    sleep_hrv = [v for t, v in hrv if s0 and s0 - timedelta(minutes=30) <= t <= s1]
    day_hrv = [v for t, v in hrv if not (s0 and s0 - timedelta(minutes=30) <= t <= s1)]

    cards = []
    if sleep:
        cards += [("Sono (dormindo)", hhmm(asleep), f"das {s0:%H:%M} às {s1:%H:%M}"),
                  ("Sono profundo", hhmm(stage_min["Deep"]), f"{stage_min['Deep']/asleep*100:.0f}% do sono · REM {hhmm(stage_min['REM'])}")]
    if sleep_hr:
        cards.append(("FC mínima no sono", f"{min(sleep_hr):.0f} bpm", f"média na noite {st.mean(sleep_hr):.0f} bpm"))
    if sleep_hrv:
        cards.append(("HRV no sono", f"{st.mean(sleep_hrv):.0f} ms", f"RMSSD médio · fora do sono {st.mean(day_hrv):.0f} ms" if day_hrv else "RMSSD médio"))
    if spo2:
        cards.append(("SpO2", f"{st.mean(v for _, v in spo2):.0f}%", f"mín {min(v for _, v in spo2):.0f}% · máx {max(v for _, v in spo2):.0f}%"))
    cards_html = "".join(f'<div class="card"><div class="k">{k}</div><div class="v">{v}</div><div class="s">{s}</div></div>' for k, v, s in cards)

    # --- hipnograma ---
    levels = {"Awake": 3, "REM": 2, "Core": 1, "Deep": 0}
    labels = {3: "Acordado", 2: "REM", 1: "Leve", 0: "Profundo"}
    sec = ""
    if sleep:
        ax = Axis(s0.replace(minute=0, second=0), (s1 + timedelta(hours=1)).replace(minute=0, second=0), -0.5, 3.5, 200)
        body = "".join(f'<line class="grid" x1="{ML}" x2="{W-MR}" y1="{ax.y(l):.1f}" y2="{ax.y(l):.1f}"/>'
                       f'<text class="tick" x="{ML-6}" y="{ax.y(l)+4:.1f}" text-anchor="end">{n}</text>' for l, n in labels.items())
        body += frame(Axis(ax.t0, ax.t1, -0.5, 3.5, 200), [])
        for a, b, s in sleep:
            lv = levels.get(s)
            if lv is None:
                continue
            x, w_ = ax.x(a), ax.x(b) - ax.x(a)
            tip = html.escape(f"{a:%H:%M}–{b:%H:%M} · {labels[lv]} · {int((b-a).total_seconds()/60)} min")
            body += (f'<rect class="stage" x="{x:.1f}" y="{ax.y(lv)-9:.1f}" width="{max(w_-1,1):.1f}" height="18" rx="3" '
                     f'data-tip="{tip}" data-x="{x+w_/2:.1f}" data-y="{ax.y(lv):.1f}"/>')
        rows = [(f"{a:%H:%M}", f"{b:%H:%M}", labels[levels[s]], int((b-a).total_seconds()/60)) for a, b, s in sleep if s in levels]
        tot = "".join(
            f'<div class="bar"><span class="bl">{labels[levels[k]]}</span>'
            f'<span class="bt"><i style="width:{stage_min[k]/in_bed*100:.1f}%"></i></span>'
            f'<span class="bv">{hhmm(stage_min[k])} · {stage_min[k]/in_bed*100:.0f}%</span></div>'
            for k in ("Deep", "Core", "REM", "Awake") if stage_min[k])
        sec = (f'<section><h2>Sono</h2><p class="sub">Fases da noite de {s0:%d/%m}. Do primeiro ao último registro de sono: {hhmm(in_bed)}.</p>'
               f'{chart(ax, body, "Hipnograma")}<div class="bars">{tot}</div>{table(rows, ["Início","Fim","Fase","Min"])}</section>')

    # --- FC ---
    ax = Axis(t0, t1, 40, max(v for _, v in hr) + 10)
    top = (int(ax.y1) // 20 + 1) * 20
    ax.y1 = top
    ticks = list(range(40, top + 1, 20))
    body = bands(ax, [(s0, s1)] if sleep else [], "band-sleep") + bands(ax, w_spans, "band-work")
    body += frame(ax, ticks) + line(ax, hr) + hit(ax, hr, lambda v: f"{v:.0f} bpm")
    rows = [(f"{t:%d/%m %H:%M}", f"{v:.0f}") for t, v in hr[::6]]
    hr_sec = (f'<section><h2>Frequência cardíaca</h2><p class="sub">Faixa azul-clara: sono. Faixa cinza: treino. '
              f'{len(hr)} medições, mín {min(v for _, v in hr):.0f} · máx {max(v for _, v in hr):.0f} bpm.</p>'
              f'{chart(ax, body, "Frequência cardíaca ao longo do tempo")}{table(rows, ["Hora","bpm (1 a cada 6)"])}</section>')

    # --- HRV ---
    hrv_sec = ""
    if hrv:
        ax = Axis(t0, t1, 0, (int(max(v for _, v in hrv)) // 20 + 1) * 20)
        body = bands(ax, [(s0, s1)] if sleep else [], "band-sleep") + bands(ax, w_spans, "band-work")
        body += frame(ax, list(range(0, int(ax.y1) + 1, 20))) + line(ax, hrv, gap=timedelta(hours=3), dots=True) \
            + hit(ax, hrv, lambda v: f"{v:.0f} ms")
        rows = [(f"{t:%d/%m %H:%M}", f"{v:.0f}") for t, v in hrv]
        hrv_sec = (f'<section><h2>Variabilidade da FC (HRV, RMSSD)</h2><p class="sub">Uma medida por hora. '
                   f'Média geral {st.mean(v for _, v in hrv):.0f} ms. Só vira indicador de recuperação com uma linha de base de vários dias.</p>'
                   f'{chart(ax, body, "HRV por hora")}{table(rows, ["Hora","ms"])}</section>')

    # --- SpO2 e temperatura ---
    ox_sec = ""
    if spo2:
        ax = Axis(t0, t1, 90, 100)
        body = bands(ax, [(s0, s1)] if sleep else [], "band-sleep") + frame(ax, [90, 94, 98, 100], unit="%")
        body += line(ax, spo2, gap=timedelta(hours=3), dots=True) + hit(ax, spo2, lambda v: f"{v:.0f}%")
        ox_sec = (f'<section><h2>Oxigênio no sangue (SpO2)</h2><p class="sub">Eixo de 90% a 100%. '
                  f'Menor valor: {min(v for _, v in spo2):.0f}%.</p>{chart(ax, body, "SpO2")}</section>')
    tp_sec = ""
    if temp:
        lo, hi = min(v for _, v in temp), max(v for _, v in temp)
        ax = Axis(t0, t1, int(lo) - 0.5 if hi - lo < 1.5 else lo - 0.5, hi + 0.5)
        ticks = [round(ax.y0 + 0.5 + i * 0.5, 1) for i in range(int((ax.y1 - ax.y0 - 0.5) / 0.5) + 1)]
        body = bands(ax, [(s0, s1)] if sleep else [], "band-sleep") + frame(ax, ticks, fmt="{:.1f}", unit="°")
        body += line(ax, temp) + hit(ax, temp, lambda v: f"{v:.1f} °C")
        tp_sec = (f'<section><h2>Temperatura</h2><p class="sub">Medida na pele (sensor de pulso), não é temperatura central. '
                  f'Faixa de {lo:.1f} a {hi:.1f} °C. Útil para ver desvios da sua própria média, não valores absolutos.</p>'
                  f'{chart(ax, body, "Temperatura")}</section>')

    # --- treinos ---
    wk_sec = ""
    if workouts:
        names = {"TraditionalStrengthTraining": "Musculação"}
        rows = "".join(
            f"<tr><td>{w['ini']:%d/%m %H:%M}</td><td>{names.get(w['tipo'], w['tipo'])}</td><td>{hhmm(w['min'])}</td>"
            f"<td>{w['fc_med']:.0f}</td><td>{w['fc_max']:.0f}</td></tr>" if w["fc_med"] else
            f"<tr><td>{w['ini']:%d/%m %H:%M}</td><td>{names.get(w['tipo'], w['tipo'])}</td><td>{hhmm(w['min'])}</td><td>–</td><td>–</td></tr>"
            for w in workouts)
        wk_sec = (f'<section><h2>Treinos</h2><div class="tw"><table><tr><th>Início</th><th>Tipo</th><th>Duração</th>'
                  f'<th>FC média</th><th>FC máx</th></tr>{rows}</table></div></section>')

    css = open(__file__.rsplit("/", 1)[0] + "/report.css", encoding="utf-8").read()
    js = open(__file__.rsplit("/", 1)[0] + "/report.js", encoding="utf-8").read()
    doc = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Relatório HALO Band</title>
<style>{css}</style></head><body><main>
<h1>Relatório HALO Band</h1>
<p class="sub">Dados da band no Apple Health de {t0:%d/%m/%Y %H:%M} a {hr[-1][0]:%d/%m/%Y %H:%M}. Só medições da fonte “{SOURCE}”.</p>
<div class="cards">{cards_html}</div>{sec}{hr_sec}{hrv_sec}{ox_sec}{tp_sec}{wk_sec}
<p class="note">Com poucos dias de dados não há linha de base: valores de HRV, FC de repouso e temperatura só ganham sentido comparados à sua própria média.</p>
<div id="tip" role="tooltip"></div></main><script>{js}</script></body></html>"""
    open(dst, "w", encoding="utf-8").write(doc)
    print(f"ok: {dst} · FC {len(hr)} · HRV {len(hrv)} · SpO2 {len(spo2)} · temp {len(temp)} · sono {len(sleep)} · treinos {len(workouts)}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
