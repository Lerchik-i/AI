import glob
import os
import tkinter as tk
from tkinter import ttk

import numpy as np
import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.statespace.sarimax import SARIMAX


def find_csv_in_folder() -> str | None:
    files = sorted(
        f for f in glob.glob("*.csv")
        if not f.startswith("forecast_")
    )
    return files[0] if files else None


def load_csv_daily(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    date_col = next((c for c in df.columns if "date" in c.lower()), df.columns[0])
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    df = df.dropna(subset=[date_col]).copy()

    sales_candidates = [
        c
        for c in df.columns
        if any(k in c.lower() for k in ["sales", "quantity", "qty", "sold", "demand", "units", "total", "revenue"])
        and pd.api.types.is_numeric_dtype(df[c])
    ]
    sales_col = sales_candidates[0] if sales_candidates else next(
        c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])
    )

    daily = (
        df.groupby(df[date_col].dt.floor("D"))[sales_col]
        .sum()
        .reset_index()
        .rename(columns={date_col: "date", sales_col: "sales"})
        .sort_values("date")
        .reset_index(drop=True)
    )
    daily["dow"] = daily["date"].dt.dayofweek
    return daily


def make_random_data(days: int = 365) -> tuple[pd.DataFrame, int]:
    seed = int(np.random.SeedSequence().entropy % 100000)
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2024-01-01", periods=days, freq="D")
    dow = dates.dayofweek
    base = rng.uniform(80, 150)
    # Разные добавки по дням недели (Пн..Вс)
    dow_effect = np.array([0, -5, 5, 10, 25, 55, 40])[dow]
    noise_std = rng.uniform(8, 18)
    seasonal = 15 * np.sin(2 * np.pi * np.arange(days) / 30.0)
    sales = base + dow_effect + seasonal + rng.normal(0, noise_std, size=days)
    df = pd.DataFrame(
        {
            "date": dates,
            "sales": np.clip(sales, 10, None),
            "dow": dow,
        }
    )
    return df, seed


def run_models(df: pd.DataFrame):
    split = int(len(df) * 0.8)
    train_df = df.iloc[:split].copy()
    test_df = df.iloc[split:].copy()
    y_true = test_df["sales"].to_numpy(dtype=float)

    # 1. Наивный прогноз (t-7)
    naive_pred = df["sales"].shift(7).iloc[split:].to_numpy(dtype=float)

    # 2. SARIMA в пошаговом режиме (one_step с обновлением фактов через .append())
    sarima_fit = SARIMAX(
        train_df["sales"].to_numpy(dtype=float),
        order=(1, 1, 1),
        seasonal_order=(1, 1, 1, 7),
        enforce_stationarity=False,
        enforce_invertibility=False,
    ).fit(disp=False)

    sarima_pred = []
    res = sarima_fit
    for y_actual in y_true:
        step_forecast = float(res.forecast(steps=1)[0])
        sarima_pred.append(step_forecast)
        # Добавляем реальный факт, не переобучая коэффициенты
        res = res.append([y_actual], refit=False)
    sarima_pred = np.array(sarima_pred)

    # 3. MLP в режиме one_step: 7 прошлых продаж + one-hot дня недели (7 чисел)
    win = 7
    series = df["sales"].to_numpy(dtype=float)
    dow_ohe = np.eye(7)[df["dow"].to_numpy(dtype=int)]  # 0..6 -> вектор из 0 и 1

    X_train, y_train = [], []
    for i in range(win, split):
        X_train.append(np.concatenate([series[i - win : i], dow_ohe[i]]))
        y_train.append(series[i])

    x_scaler = StandardScaler()
    y_scaler = StandardScaler()
    X_train_s = x_scaler.fit_transform(np.array(X_train))
    y_train_s = y_scaler.fit_transform(np.array(y_train).reshape(-1, 1)).ravel()

    mlp = MLPRegressor(
        hidden_layer_sizes=(32, 16),
        alpha=2.0,
        max_iter=1500,
        random_state=42,
        early_stopping=True,
    )
    mlp.fit(X_train_s, y_train_s)

    mlp_pred = []
    for i in range(split, len(df)):
        x_feat = np.concatenate([series[i - win : i], dow_ohe[i]]).reshape(1, -1)
        pred_s = mlp.predict(x_scaler.transform(x_feat))
        pred_val = float(y_scaler.inverse_transform(pred_s.reshape(-1, 1))[0, 0])
        mlp_pred.append(max(0.0, pred_val))
    mlp_pred = np.array(mlp_pred)

    metrics = {}
    for name, pred in [
        ("Наивный (t-7)", naive_pred),
        ("SARIMA", sarima_pred),
        ("MLP", mlp_pred),
    ]:
        mae = mean_absolute_error(y_true, pred)
        mape = mean_absolute_percentage_error(np.clip(y_true, 1e-6, None), pred) * 100
        metrics[name] = (mae, mape)

    return test_df["date"], y_true, naive_pred, sarima_pred, mlp_pred, metrics


class ForecastApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Сравнение SARIMA и MLP")
        self.root.geometry("1020x640")

        top = ttk.Frame(root, padding=10)
        top.pack(fill=tk.X)

        ttk.Button(top, text="Случайные данные", command=self.use_random).pack(side=tk.LEFT)
        ttk.Button(top, text="CSV", command=self.use_csv).pack(side=tk.LEFT, padx=(8, 0))

        self.status_label = ttk.Label(top, text="", padding=(12, 0))
        self.status_label.pack(side=tk.LEFT)

        self.metrics_label = ttk.Label(root, text="", font=("Consolas", 10), padding=(10, 4))
        self.metrics_label.pack(fill=tk.X)

        self.fig = Figure(figsize=(10, 5), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=root)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        self.use_random()

    def use_random(self):
        df, seed = make_random_data()
        self.status_label.config(text=f"Источник: случайные данные")
        self.render(df, f"Случайные данные")

    def use_csv(self):
        csv_path = find_csv_in_folder()
        if not csv_path or not os.path.exists(csv_path):
            self.status_label.config(text="CSV в папке не найден")
            return
        df = load_csv_daily(csv_path)
        self.status_label.config(text=f"Источник: {os.path.basename(csv_path)}")
        self.render(df, os.path.basename(csv_path))

    def render(self, df: pd.DataFrame, title_src: str):
        dates, y_true, naive_pred, sarima_pred, mlp_pred, metrics = run_models(df)

        self.ax.clear()
        self.ax.plot(dates, y_true, label="Факт", linewidth=2)
        self.ax.plot(dates, naive_pred, label="Наивный (t-7)", linestyle=":")
        self.ax.plot(dates, sarima_pred, label="SARIMA", linestyle="--")
        self.ax.plot(dates, mlp_pred, label="MLP", linestyle="-.")
        self.ax.set_title(f"Сравнение прогнозов ({title_src})")
        self.ax.set_xlabel("Дата")
        self.ax.set_ylabel("Продажи, шт.")
        self.ax.legend()
        self.ax.grid(alpha=0.3)
        self.fig.tight_layout()
        self.canvas.draw()

        text = " | ".join(f"{k}: MAE={v[0]:.2f}, MAPE={v[1]:.2f}%" for k, v in metrics.items())
        self.metrics_label.config(text=text)


if __name__ == "__main__":
    root = tk.Tk()
    ForecastApp(root)
    root.mainloop()
