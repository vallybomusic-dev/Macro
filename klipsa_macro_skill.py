import json, time, threading, os, sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pynput import keyboard, mouse
from pynput.keyboard import Controller as KeyController, Key
from pynput.mouse import Controller as MouseController, Button

APP_NAME = "KLIPSA MACRO SKILL"
DEFAULT_HOTKEYS = {"record": "f6", "play": "f7", "stop": "f8", "pause": "f9"}

def key_name(k):
    try:
        if isinstance(k, keyboard.KeyCode):
            return k.char if k.char is not None else str(k)
        return k.name
    except Exception:
        return str(k).replace("Key.", "")

def decode_key(name):
    if name.startswith("Key."):
        name = name[4:]
    try:
        return getattr(Key, name)
    except Exception:
        if len(name) == 1:
            return keyboard.KeyCode.from_char(name)
        return getattr(Key, name, keyboard.KeyCode.from_char(name[0]))

class RebornMacro:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("790x590")
        self.root.minsize(700, 530)
        self.root.configure(bg="#101216")
        self.events = []
        self.recording = False
        self.playing = False
        self.paused = False
        self.stop_event = threading.Event()
        self.play_thread = None
        self.start_time = 0
        self.kbd = KeyController()
        self.mouse = MouseController()
        self.hotkeys = DEFAULT_HOTKEYS.copy()
        self.hotkey_capture = None
        self.pressed = set()
        self.last_file = None
        self._build_ui()
        self.k_listener = keyboard.Listener(on_press=self._on_key_press, on_release=self._on_key_release)
        self.m_listener = mouse.Listener(on_move=self._on_move, on_click=self._on_click, on_scroll=self._on_scroll)
        self.k_listener.start()
        self.m_listener.start()
        self._refresh_status()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground="#20242c", background="#20242c", foreground="white")
        header = tk.Frame(self.root, bg="#171a20", padx=22, pady=17)
        header.pack(fill="x")
        tk.Label(header, text="KLIPSA", fg="#e84b4b", bg="#171a20",
                 font=("Segoe UI", 19, "bold")).pack(side="left")
        tk.Label(header, text=" MACRO SKILL", fg="#f2f2f2", bg="#171a20",
                 font=("Segoe UI", 19, "bold")).pack(side="left")
        tk.Label(header, text="MACRO MACRO AUTOMATION STUDIO", fg="#858b98", bg="#171a20",
                 font=("Segoe UI", 9, "bold")).pack(side="right", pady=8)

        main = tk.Frame(self.root, bg="#101216", padx=22, pady=18)
        main.pack(fill="both", expand=True)

        self.status = tk.Label(main, text="ГОТОВ К РАБОТЕ", bg="#20242c", fg="#dce2eb",
                               font=("Segoe UI", 10, "bold"), padx=12, pady=10, anchor="w")
        self.status.pack(fill="x", pady=(0, 15))

        controls = tk.Frame(main, bg="#101216")
        controls.pack(fill="x")
        self.rec_btn = self._button(controls, "●  ЗАПИСЬ", "#b9343b", self.toggle_record)
        self.rec_btn.pack(side="left", fill="x", expand=True, padx=(0, 7), ipady=12)
        self.play_btn = self._button(controls, "▶  ВОСПРОИЗВЕСТИ", "#267b50", self.play)
        self.play_btn.pack(side="left", fill="x", expand=True, padx=7, ipady=12)
        self.stop_btn = self._button(controls, "■  СТОП", "#343a46", self.stop)
        self.stop_btn.pack(side="left", fill="x", expand=True, padx=(7, 0), ipady=12)

        row = tk.Frame(main, bg="#101216")
        row.pack(fill="x", pady=16)
        self.pause_btn = self._button(row, "Ⅱ  ПАУЗА", "#343a46", self.pause)
        self.pause_btn.pack(side="left", padx=(0, 8), ipadx=16, ipady=5)
        self._button(row, "СОХРАНИТЬ", "#252a34", self.save).pack(side="right", padx=(8,0), ipadx=12, ipady=5)
        self._button(row, "ОТКРЫТЬ", "#252a34", self.open_file).pack(side="right", ipadx=12, ipady=5)

        settings = tk.Frame(main, bg="#171a20", padx=16, pady=14)
        settings.pack(fill="x", pady=(0, 14))
        tk.Label(settings, text="ПАРАМЕТРЫ ВОСПРОИЗВЕДЕНИЯ", bg="#171a20", fg="#f2f2f2",
                 font=("Segoe UI", 10, "bold")).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 12))
        tk.Label(settings, text="Скорость", bg="#171a20", fg="#aeb5c2").grid(row=1, column=0, sticky="w")
        self.speed = tk.StringVar(value="1.0x")
        ttk.Combobox(settings, textvariable=self.speed, values=["0.25x","0.5x","0.75x","1.0x","1.5x","2.0x","3.0x","5.0x"],
                     width=9, state="readonly").grid(row=1, column=1, sticky="w", padx=8)
        self.loop_var = tk.BooleanVar(value=False)
        tk.Checkbutton(settings, text="Бесконечный повтор", variable=self.loop_var, bg="#171a20",
                       fg="#e2e5eb", selectcolor="#292e38", activebackground="#171a20",
                       activeforeground="white").grid(row=1, column=2, sticky="w", padx=12)
        tk.Label(settings, text="Количество циклов", bg="#171a20", fg="#aeb5c2").grid(row=2, column=0, sticky="w", pady=(10,0))
        self.repeat_count = tk.StringVar(value="1")
        tk.Entry(settings, textvariable=self.repeat_count, width=11, bg="#252a34", fg="white",
                 insertbackground="white", relief="flat").grid(row=2, column=1, sticky="w", padx=8, pady=(10,0))

        hot = tk.Frame(main, bg="#171a20", padx=16, pady=14)
        hot.pack(fill="x")
        tk.Label(hot, text="ГОРЯЧИЕ КЛАВИШИ — НАЖМИ «ИЗМЕНИТЬ» И ВВЕДИ НОВУЮ КЛАВИШУ",
                 bg="#171a20", fg="#f2f2f2", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0,10))
        self.hotkey_labels = {}
        for action, title in [("record","Запись"),("play","Воспроизведение"),("stop","Остановка"),("pause","Пауза")]:
            line = tk.Frame(hot, bg="#171a20")
            line.pack(fill="x", pady=3)
            tk.Label(line, text=title, bg="#171a20", fg="#aeb5c2", width=20, anchor="w").pack(side="left")
            lab = tk.Label(line, text=self.hotkeys[action].upper(), bg="#252a34", fg="#ffffff",
                           width=12, padx=6, pady=4)
            lab.pack(side="left")
            self.hotkey_labels[action] = lab
            self._button(line, "ИЗМЕНИТЬ", "#303744",
                         lambda a=action: self.capture_hotkey(a)).pack(side="left", padx=10)

        footer = tk.Frame(main, bg="#101216")
        footer.pack(fill="x", pady=(13,0))
        self.count_label = tk.Label(footer, text="Действий: 0", bg="#101216", fg="#89919f")
        self.count_label.pack(side="left")
        tk.Label(footer, text="Формат проекта: .reborn", bg="#101216", fg="#69717e").pack(side="right")

    def _button(self, parent, text, color, command):
        return tk.Button(parent, text=text, command=command, bg=color, fg="white",
                         activebackground=color, activeforeground="white", relief="flat",
                         bd=0, cursor="hand2", font=("Segoe UI", 9, "bold"), padx=10)

    def _stamp(self):
        return time.perf_counter() - self.start_time

    def _record_event(self, data):
        if self.recording:
            data["t"] = self._stamp()
            self.events.append(data)
            self.root.after(0, self._update_count)

    def _on_key_press(self, key):
        name = key_name(key).lower()
        if self.hotkey_capture:
            action = self.hotkey_capture
            self.hotkey_capture = None
            self.root.after(0, lambda: self._set_hotkey(action, name))
            return
        if name in self.pressed:
            return
        self.pressed.add(name)
        action = next((a for a, k in self.hotkeys.items() if k.lower() == name), None)
        if action:
            self.root.after(0, getattr(self, {"record":"toggle_record","play":"play","stop":"stop","pause":"pause"}[action]))
            return
        self._record_event({"type":"key_down","key":name})

    def _on_key_release(self, key):
        name = key_name(key).lower()
        self.pressed.discard(name)
        if name not in [v.lower() for v in self.hotkeys.values()]:
            self._record_event({"type":"key_up","key":name})

    def _on_move(self, x, y):
        self._record_event({"type":"move","x":int(x),"y":int(y)})

    def _on_click(self, x, y, button, pressed):
        self._record_event({"type":"click","x":int(x),"y":int(y),
                            "button":str(button).replace("Button.",""),"pressed":bool(pressed)})

    def _on_scroll(self, x, y, dx, dy):
        self._record_event({"type":"scroll","x":int(x),"y":int(y),"dx":int(dx),"dy":int(dy)})

    def _set_hotkey(self, action, name):
        if name in [v.lower() for a,v in self.hotkeys.items() if a != action]:
            messagebox.showwarning("REBORN MACRO", "Эта клавиша уже назначена другой функции.")
            return
        self.hotkeys[action] = name
        self.hotkey_labels[action].config(text=name.upper())
        self.status.config(text=f"Клавиша для функции «{action}» изменена: {name.upper()}")

    def capture_hotkey(self, action):
        self.hotkey_capture = action
        self.status.config(text="НАЖМИ НОВУЮ КЛАВИШУ ДЛЯ НАЗНАЧЕНИЯ…")

    def toggle_record(self):
        if self.recording:
            self.recording = False
            self.status.config(text=f"ЗАПИСЬ ЗАВЕРШЕНА • ДЕЙСТВИЙ: {len(self.events)}")
        else:
            if self.playing: self.stop()
            self.events = []
            self.start_time = time.perf_counter()
            self.recording = True
            self.status.config(text="ИДЁТ ЗАПИСЬ • ДЕЙСТВИЯ МЫШИ И КЛАВИАТУРЫ ЗАПИСЫВАЮТСЯ")

    def play(self):
        if self.recording:
            self.toggle_record()
        if not self.events:
            messagebox.showinfo(APP_NAME, "Сначала запиши действия или открой файл макроса.")
            return
        if self.playing:
            return
        self.stop_event.clear()
        self.playing = True
        self.paused = False
        self.play_thread = threading.Thread(target=self._play_worker, daemon=True)
        self.play_thread.start()
        self.root.after(0, lambda: self.status.config(text="ВОСПРОИЗВЕДЕНИЕ МАКРОСА…"))

    def _play_worker(self):
        speed = float(self.speed.get().replace("x",""))
        try:
            cycles = 999999999 if self.loop_var.get() else max(1, int(self.repeat_count.get()))
        except ValueError:
            cycles = 1
        try:
            for _ in range(cycles):
                if self.stop_event.is_set(): break
                prev = 0.0
                for ev in self.events:
                    while self.paused and not self.stop_event.is_set():
                        time.sleep(0.05)
                    if self.stop_event.is_set(): break
                    delay = max(0, (ev["t"] - prev) / speed)
                    if self.stop_event.wait(delay): break
                    self._execute(ev)
                    prev = ev["t"]
                if self.stop_event.is_set(): break
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror(APP_NAME, f"Ошибка воспроизведения: {e}"))
        self.playing = False
        self.paused = False
        self.root.after(0, lambda: self.status.config(text="ВОСПРОИЗВЕДЕНИЕ ОСТАНОВЛЕНО" if self.stop_event.is_set() else "ВОСПРОИЗВЕДЕНИЕ ЗАВЕРШЕНО"))

    def _execute(self, ev):
        typ = ev["type"]
        if typ == "move":
            self.mouse.position = (ev["x"], ev["y"])
        elif typ == "click":
            self.mouse.position = (ev["x"], ev["y"])
            b = getattr(Button, ev["button"])
            (self.mouse.press if ev["pressed"] else self.mouse.release)(b)
        elif typ == "scroll":
            self.mouse.position = (ev["x"], ev["y"])
            self.mouse.scroll(ev["dx"], ev["dy"])
        elif typ in ("key_down","key_up"):
            k = decode_key(ev["key"])
            (self.kbd.press if typ == "key_down" else self.kbd.release)(k)

    def pause(self):
        if self.playing:
            self.paused = not self.paused
            self.status.config(text="ПАУЗА" if self.paused else "ВОСПРОИЗВЕДЕНИЕ МАКРОСА…")

    def stop(self):
        self.stop_event.set()
        self.recording = False
        self.paused = False
        self.status.config(text="ОСТАНОВЛЕНО")

    def save(self):
        if not self.events:
            messagebox.showinfo(APP_NAME, "Нет записанных действий для сохранения.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".reborn",
            filetypes=[("REBORN Macro","*.reborn"),("JSON","*.json")])
        if not path: return
        data = {"format":"reborn-macro","version":1,"events":self.events,"hotkeys":self.hotkeys}
        with open(path,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False,indent=2)
        self.last_file = path
        self.status.config(text=f"СОХРАНЕНО: {os.path.basename(path)}")

    def open_file(self):
        path = filedialog.askopenfilename(filetypes=[("REBORN Macro","*.reborn *.json"),("All files","*.*")])
        if not path: return
        try:
            with open(path,"r",encoding="utf-8") as f: data=json.load(f)
            if data.get("format") != "reborn-macro": raise ValueError("Неподдерживаемый формат файла")
            self.events = data.get("events",[])
            self.last_file = path
            self._update_count()
            self.status.config(text=f"ЗАГРУЖЕН МАКРОС: {os.path.basename(path)}")
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Не удалось открыть файл:\n{e}")

    def _update_count(self):
        self.count_label.config(text=f"Действий: {len(self.events):,}")

    def _refresh_status(self):
        self._update_count()
        self.root.after(500, self._refresh_status)

    def close(self):
        self.stop()
        try:
            self.k_listener.stop()
            self.m_listener.stop()
        except Exception: pass
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = RebornMacro(root)
    root.mainloop()
