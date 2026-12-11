import time
import random
import tkinter as tk
from tkinter import ttk, messagebox

import numpy as np
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.lines import Line2D

# =====================================================================
# 1. ДАННЫЕ
# =====================================================================
DATA = np.array([
    [9, -2], [1, 14], [-3, 15], [-14, 7], [-15, 6], [10, -2],
    [-1, 14], [10, -3], [0, 12], [7, -1], [-11, 8],
], dtype=float)

COLORS = ["#1f77b4", "#e6550d", "#2ca02c", "#9467bd", "#8c564b", "#17becf"]

# Все параметры обучения жёстко зашиты
PARAMS = dict(M=3, eta0=0.5, decay=0.9, max_epochs=200,
              eps=0.001, p_min=0.75, seed=0)


# =====================================================================
# 2. АЛГОРИТМЫ
# =====================================================================
def normalize(a):
    return a / np.linalg.norm(a, axis=-1, keepdims=True)


def random_weights(M, seed=None):
    rng = np.random.default_rng(seed)
    raw = rng.uniform(-1, 1, size=(M, 2))
    return raw, normalize(raw)


def train(Xn, W0, eta0, decay, max_epochs, eps, fatigue, p_min, seed):
    rng = np.random.default_rng(seed + 1000)
    W = W0.copy()
    M = len(W)
    p = np.ones(M)
    history = [W.copy()]
    shifts, etas = [], []
    p_hist = [p.copy()]
    wins = np.zeros(M, dtype=int)

    for k in range(max_epochs):
        eta = eta0 * decay ** k
        W_before = W.copy()
        for i in rng.permutation(len(Xn)):
            x = Xn[i]
            y = W @ x
            if fatigue:
                allowed = p >= p_min
                if allowed.any():
                    y = np.where(allowed, y, -np.inf)
            r = int(np.argmax(y))
            W[r] = W[r] + eta * (x - W[r])
            W[r] = W[r] / np.linalg.norm(W[r])
            wins[r] += 1
            if fatigue:
                p = p + 1.0 / M
                p[r] = p[r] - 1.0 / M - p_min
                p_hist.append(p.copy())
        shift = np.abs(W - W_before).max()
        history.append(W.copy())
        shifts.append(shift)
        etas.append(eta)
        if shift < eps:
            break
    return dict(W=W, history=history, shifts=shifts, etas=etas,
                p_hist=np.array(p_hist), wins=wins, epochs=len(shifts))


def assign(Xn, W):
    return (Xn @ W.T).argmax(axis=1)


def quant_error(Xn, W):
    return float(((Xn - W[assign(Xn, W)]) ** 2).sum())


def kmeans_error(X, k, tries=10):
    best = np.inf
    for t in range(tries):
        rng = np.random.default_rng(t)
        C = X[rng.choice(len(X), k, replace=False)]
        for _ in range(50):
            lab = ((X[:, None, :] - C[None, :, :]) ** 2).sum(2).argmin(1)
            C = np.array([X[lab == j].mean(0) if (lab == j).any() else C[j]
                          for j in range(k)])
        lab = ((X[:, None, :] - C[None, :, :]) ** 2).sum(2).argmin(1)
        best = min(best, float(((X - C[lab]) ** 2).sum()))
    return best


def time_train(repeats, **kw):
    t0 = time.perf_counter()
    for _ in range(repeats):
        train(**kw)
    return (time.perf_counter() - t0) / repeats * 1000


def scale_weights(X, W, labels):
    M = len(W)
    Ws = np.full((M, 2), np.nan)
    centers = np.full((M, 2), np.nan)
    scales = np.full(M, np.nan)
    for m in range(M):
        pts = X[labels == m]
        if len(pts) == 0:
            continue
        centers[m] = pts.mean(axis=0)
        scales[m] = centers[m] @ W[m]
        Ws[m] = scales[m] * W[m]
    return Ws, centers, scales


def compute_all(P, W_raw):
    X = DATA
    Xn = normalize(X)
    M = P["M"]
    R = dict(P=P, X=X, Xn=Xn, M=M)

    R["elbow"] = [kmeans_error(X, k) for k in range(1, 7)]

    R["W_raw"] = np.asarray(W_raw, dtype=float)
    R["W0"] = normalize(R["W_raw"])

    kw = dict(Xn=Xn, W0=R["W0"], eta0=P["eta0"], decay=P["decay"],
              max_epochs=P["max_epochs"], eps=P["eps"],
              p_min=P["p_min"], seed=P["seed"])
    R["classic"] = train(fatigue=False, **kw)
    R["fatigue"] = train(fatigue=True, **kw)
    for name, flag in (("classic", False), ("fatigue", True)):
        res = R[name]
        res["labels"] = assign(Xn, res["W"])
        res["D"] = quant_error(Xn, res["W"])
        res["dead"] = [m for m in range(M) if m not in res["labels"]]
        res["time_ms"] = time_train(30, fatigue=flag, **kw)
        res["Ws"], res["centers"], res["scales"] = scale_weights(
            X, res["W"], res["labels"])

    # статистика (не зависит от пользовательских весов)
    ok = {"classic": 0, "fatigue": 0}
    N_SEEDS = 100
    for s in range(N_SEEDS):
        _, W0 = random_weights(M, s)
        kw_s = dict(kw, W0=W0, seed=s)
        for name, flag in (("classic", False), ("fatigue", True)):
            W = train(fatigue=flag, **kw_s)["W"]
            if len(set(assign(Xn, W))) == M:
                ok[name] += 1
    R["stats"] = {k: 100.0 * v / N_SEEDS for k, v in ok.items()}
    R["n_seeds"] = N_SEEDS
    return R


# =====================================================================
# 3. РИСОВАНИЕ
# =====================================================================
def style_plane(ax, lim=None):
    ax.axhline(0, color="k", lw=0.7)
    ax.axvline(0, color="k", lw=0.7)
    ax.set_aspect("equal")
    ax.grid(True, linestyle=":", alpha=0.5)
    if lim is not None:
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim, lim)


def draw_unit_circle(ax):
    t = np.linspace(0, 2 * np.pi, 200)
    ax.plot(np.cos(t), np.sin(t), color="gray", lw=1, linestyle="--")


def draw_arrow(ax, vec, color, label=None, lw=2.5):
    ax.annotate("", xy=vec, xytext=(0, 0),
                arrowprops=dict(arrowstyle="-|>", color=color, lw=lw,
                                mutation_scale=18))
    if label:
        ax.text(vec[0] * 1.08, vec[1] * 1.08, label, color=color,
                fontsize=11, weight="bold")


def draw_points(ax, pts, labels, M, dead=()):
    for m in range(M):
        sel = labels == m
        if sel.any():
            ax.scatter(pts[sel, 0], pts[sel, 1], s=55, color=COLORS[m],
                       edgecolor="k", zorder=3,
                       label=f"кластер {m + 1} ({sel.sum()} т.)")
    for i, (x, y) in enumerate(pts):
        ax.annotate(str(i + 1), (x, y), textcoords="offset points",
                    xytext=(4, 4), fontsize=8)


# -------- Вкладка 1: данные + локоть --------
def plot_data(fig, R):
    X = R["X"]
    ax1 = fig.add_subplot(121)
    ax1.scatter(X[:, 0], X[:, 1], s=60, color="#444", edgecolor="k", zorder=3)
    for i, (x, y) in enumerate(X):
        ax1.annotate(str(i + 1), (x, y), textcoords="offset points", xytext=(5, 5))
    style_plane(ax1)
    ax1.set_title("Исходные данные: 11 объектов\nвидно 3 скопления")
    ax1.set_xlabel("признак 1")
    ax1.set_ylabel("признак 2")

    ax2 = fig.add_subplot(122)
    ks = list(range(1, 7))
    ax2.plot(ks, R["elbow"], "o-", color="#1f77b4")
    ax2.axvline(R["M"], color="red", linestyle="--", label=f"M = {R['M']}")
    ax2.set_title("Метод «локтя»: после 3 кластеров\nошибка почти не падает")
    ax2.set_xlabel("число кластеров k")
    ax2.set_ylabel("сумма квадратов расстояний D")
    ax2.legend()
    ax2.grid(True, linestyle=":", alpha=0.6)


# -------- Вкладка 2: П.2 + П.3 раздельно (2 круга) --------
def plot_training_both(fig, R):
    Xn = R["Xn"]
    
    # Создаем два графика (слева и справа)
    ax1 = fig.add_subplot(121)
    ax2 = fig.add_subplot(122)
    
    for ax, (name, title) in zip([ax1, ax2], 
                                 [("classic", "П.2. Классический алгоритм"),
                                  ("fatigue", "П.3. С утомляемостью")]):
        draw_unit_circle(ax)
        ax.scatter(Xn[:, 0], Xn[:, 1], s=50, color="lightgray",
                   edgecolor="gray", zorder=2, label="объекты")
        
        res = R[name]
        for m in range(R["M"]):
            tr = np.array([h[m] for h in res["history"]])
            # Рисуем траекторию
            ax.plot(tr[:, 0], tr[:, 1], marker="o", ms=3, color=COLORS[m], 
                    lw=1.8, alpha=0.9, zorder=3)
            # Старт
            ax.plot(*tr[0], "s", ms=9, mfc="white", mec=COLORS[m],
                    mew=2, zorder=4)
            # Финиш
            ax.plot(*tr[-1], "*", ms=15, color=COLORS[m],
                    mec="k", zorder=5)
            
        style_plane(ax, 1.4)
        ax.set_title(title)
        
        # Легенда для каждого графика
        legend_elems = [
            Line2D([0], [0], marker="s", color="w", mfc="white", mec="k",
                   ms=9, label="старт"),
            Line2D([0], [0], marker="*", color="k", ls="", ms=12,
                   label="финиш"),
            Line2D([0], [0], marker="o", color="gray", ls="-", ms=4,
                   label="путь веса"),
        ]
        ax.legend(handles=legend_elems, loc="lower right", fontsize=8)


# -------- Вкладка 3: сравнение --------
def plot_compare(fig, R):
    names = ["классический", "с утомляемостью"]
    cols = ["#999", "#1f77b4"]
    c, f = R["classic"], R["fatigue"]

    def bars(ax, vals, title, fmt):
        b = ax.bar(names, vals, color=cols)
        for rect, v in zip(b, vals):
            ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height(),
                    fmt % v, ha="center", va="bottom", fontsize=10)
        ax.set_title(title)
        ax.grid(True, axis="y", linestyle=":", alpha=0.6)
        ax.set_ylim(0, max(vals) * 1.2 + 1e-9)

    bars(fig.add_subplot(131), [c["epochs"], f["epochs"]],
         "Циклов до остановки", "%d")
    bars(fig.add_subplot(132), [c["time_ms"], f["time_ms"]],
         "Время обучения, мс", "%.2f")


# -------- Вкладка 4: П.4 нормированные --------
def plot_final(fig, R):
    for j, (name, title) in enumerate((("classic", "Классический алгоритм"),
                                       ("fatigue", "С утомляемостью"))):
        res = R[name]
        ax = fig.add_subplot(1, 2, j + 1)
        draw_unit_circle(ax)
        draw_points(ax, R["Xn"], res["labels"], R["M"])
        for m in range(R["M"]):
            draw_arrow(ax, res["W"][m], COLORS[m], label=f"w{m + 1}")
        style_plane(ax, 1.4)
        dead = ", ".join(f"w{m + 1}" for m in res["dead"])
        ttl = f"П.4. {title}" + (f"\nМЁРТВЫЙ нейрон: {dead}" if dead
                                  else "\nвсе нейроны работают")
        ax.set_title(ttl)
        ax.legend(loc="lower right", fontsize=8)

        wtxt = "\n".join(
            f"w{m + 1} = ({res['W'][m][0]:+.3f}; {res['W'][m][1]:+.3f})"
            for m in range(R["M"]))
        ax.text(0.02, 0.98, "Итоговые веса:\n" + wtxt,
                transform=ax.transAxes, fontsize=9, va="top",
                family="monospace",
                bbox=dict(boxstyle="round", fc="white", ec="gray", alpha=0.85))


# -------- Вкладка 5: П.5 масштабирование --------
def plot_scaled(fig, R):
    X = R["X"]
    for j, (name, title) in enumerate((("classic", "Классический алгоритм"),
                                       ("fatigue", "С утомляемостью"))):
        res = R[name]
        ax = fig.add_subplot(1, 2, j + 1)
        draw_points(ax, X, res["labels"], R["M"])
        for m in range(R["M"]):
            if np.isnan(res["scales"][m]):
                continue
            draw_arrow(ax, res["Ws"][m], COLORS[m], label=f"w{m + 1}")
            ax.plot(*res["centers"][m], "X", ms=12, color=COLORS[m],
                    mec="k", zorder=5)
        style_plane(ax)
        ax.set_xlim(-20, 20)
        ax.set_ylim(-20, 20)
        ax.set_title(f"П.5. {title}\n")
        ax.legend(loc="lower left", fontsize=8)

        lines = []
        for m in range(R["M"]):
            if np.isnan(res["scales"][m]):
                lines.append(f"w{m + 1} = мёртвый")
            else:
                lines.append(
                    f"w{m + 1} = ({res['Ws'][m][0]:+.2f}; {res['Ws'][m][1]:+.2f})")
        ax.text(0.98, 0.98, "Итоговые масштаб. веса:\n" + "\n".join(lines),
                transform=ax.transAxes, fontsize=9, va="top", ha="right",
                family="monospace",
                bbox=dict(boxstyle="round", fc="white", ec="gray",
                          alpha=0.85))


# =====================================================================
# 5. ОКНО
# =====================================================================
class App:
    TABS = [
        ("Данные и кластеры", plot_data),
        ("П.2+П.3 Обучение", plot_training_both),
        ("П.3 Сравнение", plot_compare),
        ("П.4 Нормированные", plot_final),
        ("П.5 Масштабирование", plot_scaled),
    ]

    def __init__(self, root):
        self.root = root
        self.root.title("SOM Кохонена")
        self.root.geometry("1400x820")

        # ------- левая панель -------
        left = tk.Frame(root, padx=10, pady=10)
        left.pack(side="left", fill="y")

        tk.Label(left, text="Начальные веса",
                 font=("Arial", 11, "bold")).pack(anchor="w", pady=(0, 8))

        self.w_entries = []
        for m in range(PARAMS["M"]):
            row = tk.Frame(left)
            row.pack(anchor="w", pady=3)
            tk.Label(row, text=f"w{m + 1} = (").pack(side="left")
            ex = tk.Entry(row, width=7)
            ex.pack(side="left")
            tk.Label(row, text=";").pack(side="left")
            ey = tk.Entry(row, width=7)
            ey.pack(side="left")
            tk.Label(row, text=")").pack(side="left")
            self.w_entries.append((ex, ey))

        tk.Button(left, text="Случайные w",
                  command=self.random_weights_into_entries
                  ).pack(fill="x", pady=(14, 6))
        tk.Button(left, text="ВЫПОЛНИТЬ", bg="#A24CAF", fg="white",
                  font=("Arial", 11, "bold"),
                  command=self.run).pack(fill="x")

        
        # ------- правая панель: вкладки -------
        right = tk.Frame(root, padx=10, pady=10)
        right.pack(side="right", fill="both", expand=True)

        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True)

        self.figs, self.canvases = [], []
        for title, _ in self.TABS:
            frame = tk.Frame(self.nb, bg="white")
            self.nb.add(frame, text=title)
            fig = Figure(figsize=(9, 4.6), dpi=100)
            canvas = FigureCanvasTkAgg(fig, master=frame)
            canvas.get_tk_widget().pack(fill="both", expand=True)
            self.figs.append(fig)
            self.canvases.append(canvas)

        # первичная инициализация весов и отрисовка
        self.random_weights_into_entries()
        self.run()

    # ---------- работа с полями весов ----------
    def random_weights_into_entries(self):
        rng = np.random.default_rng()
        raw = rng.uniform(-1, 1, size=(PARAMS["M"], 2))
        norm = normalize(raw)
        for m, (ex, ey) in enumerate(self.w_entries):
            ex.delete(0, "end")
            ex.insert(0, f"{norm[m, 0]:+.3f}")
            ey.delete(0, "end")
            ey.insert(0, f"{norm[m, 1]:+.3f}")

    def read_weights(self):
        W = []
        for ex, ey in self.w_entries:
            x = float(ex.get().replace(",", "."))
            y = float(ey.get().replace(",", "."))
            W.append([x, y])
        W = np.asarray(W, dtype=float)
        if (np.linalg.norm(W, axis=1) < 1e-12).any():
            raise ValueError("Нулевой вектор нельзя нормировать")
        return W

    def run(self):
        try:
            W_raw = self.read_weights()
            R = compute_all(PARAMS, W_raw)
        except Exception as ex:
            messagebox.showerror("Ошибка", f"Не удалось выполнить:\n{ex}")
            return

        for fig, canvas, (_, draw) in zip(self.figs, self.canvases, self.TABS):
            fig.clear()
            draw(fig, R)
            fig.tight_layout()
            canvas.draw()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()