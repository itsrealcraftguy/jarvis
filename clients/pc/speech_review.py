"""Small local editor before dispatching a spoken Jarvis command."""
import sys
import tkinter as tk
from tkinter import ttk


def review(initial):
    root = tk.Tk()
    root.title("Jarvis · Sprachbefehl prüfen")
    root.attributes("-topmost", True)
    root.minsize(360, 135)
    frame = ttk.Frame(root, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Das habe ich verstanden").pack(anchor="w", pady=(0, 9))
    entry = ttk.Entry(frame, width=54)
    entry.insert(0, initial)
    entry.pack(fill="x")
    buttons = ttk.Frame(frame)
    buttons.pack(anchor="e", pady=(12, 0))

    def submit(*_):
        print(entry.get().strip(), flush=True)
        root.destroy()

    ttk.Button(buttons, text="Verwerfen", command=root.destroy).pack(side="left", padx=6)
    ttk.Button(buttons, text="Senden", command=submit).pack(side="left")
    root.bind("<Return>", submit)
    root.bind("<Escape>", lambda _: root.destroy())
    entry.focus_set()
    root.mainloop()


if __name__ == "__main__":
    review(sys.argv[1])
