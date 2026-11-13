import os
import tkinter as tk
from tkinter import messagebox

# Пути к файлам
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RULES_FILE = os.path.join(BASE_DIR, "rules.txt")
SETS_FILE = os.path.join(BASE_DIR, "fuzzy_sets.txt")

class FuzzySystem:
    def __init__(self):
        self.sets = {}
        self.rules = []
        self.load_data()

    def load_data(self):
        if os.path.exists(SETS_FILE):
            with open(SETS_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    parts = line.split("=")
                    if len(parts) >= 3:
                        var = parts[0].strip()
                        term = parts[1].strip()
                        coords_str = parts[2].strip().strip("()")
                        try:
                            coords = tuple(map(float, coords_str.split(",")))
                            if var not in self.sets:
                                self.sets[var] = {}
                            self.sets[var][term] = coords
                        except ValueError:
                            pass

        if os.path.exists(RULES_FILE):
            with open(RULES_FILE, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "ЕСЛИ" not in line:
                        continue
                    try:
                        cond_part, concl_part = line.split("ЕСЛИ")[1].split("ТО")
                        conds = []
                        for c in cond_part.split(" И "):
                            v, t = c.strip().split("=")
                            conds.append((v.strip(), t.strip()))
                        cv, ct = concl_part.strip().split("=")
                        self.rules.append({"cond": conds, "concl": (cv.strip(), ct.strip())})
                    except Exception:
                        pass

    def membership(self, x, triangle):
        a, b, c = triangle
        if x <= a or x >= c: return 0.0
        if x == b: return 1.0
        if x < b: return (x - a) / (b - a)
        return (c - x) / (c - b)

    def fuzzify(self, val, var):
        res = {}
        if var in self.sets:
            for term, tri in self.sets[var].items():
                res[term] = self.membership(val, tri)
        return res

    def implicate(self, alpha, mu_B, impl_type):
        if impl_type == "Мамдани":
            return min(alpha, mu_B)
        elif impl_type == "Ларсена":
            return alpha * mu_B
        return 0.0

    def aggregate(self, val1, val2, agg_type):
        if agg_type == "max":
            return max(val1, val2)
        elif agg_type == "sum":
            return min(1.0, val1 + val2)
        return max(val1, val2)

    def get_output_grid(self, out_var):
        if out_var not in self.sets or not self.sets[out_var]:
            return []
        min_val = min(tri[0] for tri in self.sets[out_var].values())
        max_val = max(tri[2] for tri in self.sets[out_var].values())
        return list(range(int(min_val), int(max_val) + 1, 1))


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Нечеткая система логического вывода")
        self.root.geometry("1100x800")
        self.fs = FuzzySystem()

        left = tk.Frame(root, padx=10, pady=10)
        left.pack(side="left", fill="y")

        tk.Label(left, text="Режим работы:", font=("Arial", 10, "bold")).pack(anchor="w", pady=(0, 5))
        self.mode_var = tk.StringVar(value="1")
        tk.Radiobutton(left, text="1 входная переменная", variable=self.mode_var, value="1", command=self.toggle_mode).pack(anchor="w")
        tk.Radiobutton(left, text="3 входные переменные", variable=self.mode_var, value="3", command=self.toggle_mode).pack(anchor="w")

        tk.Label(left, text="Оператор агрегации:", font=("Arial", 10, "bold")).pack(anchor="w", pady=(15, 5))
        self.agg_var = tk.StringVar(value="max")
        tk.OptionMenu(left, self.agg_var, "max", "sum").pack(fill="x")

        self.input_frame = tk.Frame(left, pady=10)
        self.input_frame.pack(fill="x")
        
        self.entries = {}
        self.labels = {}
        
        vars_1 = [("Температура", "Температура (°C)")]
        vars_3 = [("Температура_3вх", "Температура (°C)"), 
                  ("Влажность", "Влажность (%)"), 
                  ("Вес_теста", "Вес теста (г)")]
        
        for var, label_text in vars_1 + vars_3:
            lbl = tk.Label(self.input_frame, text=label_text)
            ent = tk.Entry(self.input_frame)
            self.labels[var] = lbl
            self.entries[var] = ent

        tk.Button(left, text="ВЫПОЛНИТЬ ВЫВОД", bg="#A24CAF", fg="white", font=("Arial", 11, "bold"), 
                  command=self.run).pack(fill="x", pady=20)

        right = tk.Frame(root, padx=10, pady=10)
        right.pack(side="right", fill="both", expand=True)

        tk.Label(right, text="Протокол вычислений и результаты:", font=("Arial", 10, "bold")).pack(anchor="w")
        self.output = tk.Text(right, height=30, state="disabled", bg="#f5f5f5", font=("Consolas", 10))
        self.output.pack(fill="both", expand=True)

        self.toggle_mode()

    def toggle_mode(self):
        for widget in self.input_frame.winfo_children():
            widget.pack_forget()

        mode = self.mode_var.get()
        if mode == "1":
            self.labels["Температура"].pack(anchor="w", pady=(0, 2))
            self.entries["Температура"].pack(fill="x", pady=(0, 10))
            self.entries["Температура"].delete(0, "end")
            self.entries["Температура"].insert(0, "177") # Значение, при котором срабатывают 2 правила
        else:
            for var in ["Температура_3вх", "Влажность", "Вес_теста"]:
                self.labels[var].pack(anchor="w", pady=(0, 2))
                self.entries[var].pack(fill="x", pady=(0, 10))
            self.entries["Температура_3вх"].delete(0, "end")
            self.entries["Температура_3вх"].insert(0, "205")
            self.entries["Влажность"].delete(0, "end")
            self.entries["Влажность"].insert(0, "65")
            self.entries["Вес_теста"].delete(0, "end")
            self.entries["Вес_теста"].insert(0, "380")

    def log(self, msg):
        self.output.configure(state="normal")
        self.output.insert("end", msg + "\n")
        self.output.see("end")
        self.output.configure(state="disabled")

    def get_fired_rules(self, inputs):
        fuzzified = {var: self.fs.fuzzify(val, var) for var, val in inputs.items()}
        fired = []
        for r_idx, rule in enumerate(self.fs.rules):
            if len(rule['cond']) != len(inputs): continue
            alphas = [fuzzified.get(var, {}).get(term, 0.0) for var, term in rule['cond']]
            alpha = min(alphas) if alphas else 0.0
            if alpha > 0:
                fired.append((r_idx, rule, alpha))
        return fired

    def defuzz(self, y_grid, mu_grid):
        num = sum(y * mu for y, mu in zip(y_grid, mu_grid))
        den = sum(mu_grid)
        return num, den, (num / den if den > 0 else 0.0)

    def run(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")
        
        mode = self.mode_var.get()
        agg = self.agg_var.get()
        
        try:
            if mode == "1":
                t = float(self.entries["Температура"].get())
                inputs = {"Температура": t}
                self.log(f"=== РЕЖИМ 1 ВХОД ===\nВход: Температура = {t} °C. Агрегация: {agg}")
                
                fuzz_vals = self.fs.fuzzify(t, 'Температура')
                nonzero = {k: round(v, 2) for k, v in fuzz_vals.items() if v > 0}
                self.log(f"Фазификация: {nonzero}\n")
                
                fired = self.get_fired_rules(inputs)
                if not fired:
                    self.log("Ни одно правило не сработало.")
                    return

                y_grid = self.fs.get_output_grid("Время")

                for impl in ["Мамдани", "Ларсена"]:
                    self.log(f"\n================ Импликация: {impl} ================")
                    
                    # --- АЛГОРИТМ 1 ---
                    self.log(f"\n[Алгоритм 1] Сначала вычисляем выходы каждого правила, затем агрегируем:")
                    agg_1 = [0.0] * len(y_grid)
                    for r_idx, rule, alpha in fired:
                        out_t = rule['concl'][1]
                        tri = self.fs.sets["Время"][out_t]
                        rule_out = [self.fs.implicate(alpha, self.fs.membership(y, tri), impl) for y in y_grid]
                        self.log(f"  Правило {r_idx+1} (alpha={round(alpha,2)}): B'{r_idx+1} (для {out_t})")
                        for i in range(len(agg_1)):
                            agg_1[i] = self.fs.aggregate(agg_1[i], rule_out[i], agg)
                    n1, d1, res1 = self.defuzz(y_grid, agg_1)
                    self.log(f"  Агрегация -> Сумма(y*mu)={round(n1,1)}, Сумма(mu)={round(d1,2)}")
                    self.log(f"  Результат 1: {round(res1, 2)} мин")

                    # --- АЛГОРИТМ 2 ---
                    self.log(f"\n[Алгоритм 2] Сначала агрегируем правила (матрицы), затем вычисляем выход:")
                    agg_2 = [0.0] * len(y_grid)
                    for r_idx, rule, alpha in fired:
                        out_t = rule['concl'][1]
                        tri = self.fs.sets["Время"][out_t]
                        rule_out = [self.fs.implicate(alpha, self.fs.membership(y, tri), impl) for y in y_grid]
                        for i in range(len(agg_2)):
                            agg_2[i] = self.fs.aggregate(agg_2[i], rule_out[i], agg)
                    n2, d2, res2 = self.defuzz(y_grid, agg_2)
                    self.log(f"  Объединенная матрица R -> Сумма(y*mu)={round(n2,1)}, Сумма(mu)={round(d2,2)}")
                    self.log(f"  Результат 2: {round(res2, 2)} мин")

                    # --- АЛГОРИТМ 3 ---
                    self.log(f"\n[Алгоритм 3] Через уровни истинности (alpha):")
                    agg_3 = [0.0] * len(y_grid)
                    for r_idx, rule, alpha in fired:
                        out_t = rule['concl'][1]
                        tri = self.fs.sets["Время"][out_t]
                        rule_out = [self.fs.implicate(alpha, self.fs.membership(y, tri), impl) for y in y_grid]
                        for i in range(len(agg_3)):
                            agg_3[i] = self.fs.aggregate(agg_3[i], rule_out[i], agg)
                    n3, d3, res3 = self.defuzz(y_grid, agg_3)
                    self.log(f"  Агрегация выходов -> Сумма(y*mu)={round(n3,1)}, Сумма(mu)={round(d3,2)}")
                    self.log(f"  Результат 3: {round(res3, 2)} мин")
                
            else:
                # РЕЖИМ 3 ВХОДА
                t = float(self.entries["Температура_3вх"].get())
                h = float(self.entries["Влажность"].get())
                w = float(self.entries["Вес_теста"].get())
                inputs = {"Температура_3вх": t, "Влажность": h, "Вес_теста": w}
                self.log(f"=== РЕЖИМ 3 ВХОДА ===\nВход: Температура={t}, Влажность={h}, Вес={w}. Агрегация: {agg}\n")
                
                self.log("Фазификация:")
                for var, val in inputs.items():
                    fz = self.fs.fuzzify(val, var)
                    nz = {k: round(v, 2) for k, v in fz.items() if v > 0}
                    self.log(f"  {var}={val} -> {nz}")
                
                fired = self.get_fired_rules(inputs)
                y_grid = self.fs.get_output_grid("Время_3вх")

                for impl in ["Мамдани", "Ларсена"]:
                    self.log(f"\n================ Импликация: {impl} ================")
                    self.log(f"  [Алгоритм 3] Вычисление уровней истинности:")
                    agg_3 = [0.0] * len(y_grid)
                    for r_idx, rule, alpha in fired:
                        out_t = rule['concl'][1]
                        tri = self.fs.sets["Время_3вх"][out_t]
                        rule_out = [self.fs.implicate(alpha, self.fs.membership(y, tri), impl) for y in y_grid]
                        self.log(f"    Правило {r_idx+1}: alpha={round(alpha,2)}, выход={out_t}")
                        for i in range(len(agg_3)):
                            agg_3[i] = self.fs.aggregate(agg_3[i], rule_out[i], agg)
                    n3, d3, res3 = self.defuzz(y_grid, agg_3)
                    self.log(f"  Дефазификация: Сумма(y*mu)={round(n3,1)}, Сумма(mu)={round(d3,2)}")
                    self.log(f"  Итоговый результат: {round(res3, 2)} мин\n")
            
        except Exception as e:
            messagebox.showerror("Ошибка", f"Произошла ошибка:\n{str(e)}")

if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()