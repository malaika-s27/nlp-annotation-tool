import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import os, json, shutil
from datetime import datetime
from collections import Counter, defaultdict

# ================= DIRECTORIES =================
BASE = "data"
ANN = os.path.join(BASE, "annotations")
BACKUP = os.path.join(BASE, "backup")
SUMMARY = os.path.join(BASE, "summaries")

for d in [BASE, ANN, BACKUP, SUMMARY]:
    os.makedirs(d, exist_ok=True)


class NLPLabelingTool:

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("NLP Annotation Tool")
        self.root.geometry("1350x750")

        # -------- STATE --------
        self.labels = {
            "PERSON": "#8fd3f4",
            "LOCATION": "#a8e6a1",
            "POSITIVE": "#fff59d"
        }

        self.folder = None
        self.text_files = []
        self.current_idx = 0
        self.current_file = None
        self.annotations = []

        self.build_ui()
        self.bind_shortcuts()

    # ================= UI =================
    def build_ui(self):
        # ---------- TOP BAR ----------
        top = tk.Frame(self.root)
        top.pack(fill=tk.X)

        tk.Button(top, text="Load Folder", command=self.load_folder).pack(side=tk.LEFT)
        tk.Button(top, text="Prev", command=self.prev_file).pack(side=tk.LEFT)
        tk.Button(top, text="Next", command=self.next_file).pack(side=tk.LEFT)

        tk.Button(top, text="Save (Ctrl+S)", command=self.save_json).pack(side=tk.LEFT, padx=5)
        tk.Button(top, text="Export Summary (Ctrl+E)", command=self.export_summary).pack(side=tk.LEFT)

        # ---------- MAIN ----------
        main = tk.Frame(self.root)
        main.pack(expand=True, fill=tk.BOTH)

        # FILE LIST
        self.file_list = tk.Listbox(main, width=25)
        self.file_list.pack(side=tk.LEFT, fill=tk.Y)
        self.file_list.bind("<<ListboxSelect>>", self.select_file)

        # TEXT VIEWER
        self.text = tk.Text(main, wrap="word")
        self.text.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)

        # ---------- RIGHT PANEL ----------
        right = tk.Frame(main, width=350)
        right.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(right, text="Search / Filter").pack()
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.refresh_ann_list())
        tk.Entry(right, textvariable=self.search_var).pack(fill=tk.X, padx=5)

        tk.Label(right, text="Annotations").pack()
        self.ann_list = tk.Listbox(right)
        self.ann_list.pack(expand=True, fill=tk.BOTH)

        tk.Button(right, text="Edit Annotation", command=self.edit_annotation).pack(fill=tk.X)
        tk.Button(right, text="Delete Annotation", command=self.delete_annotation).pack(fill=tk.X)
        tk.Button(right, text="Statistics", command=self.show_stats).pack(fill=tk.X)

        # ---------- LABEL MANAGER ----------
        bottom = tk.Frame(self.root)
        bottom.pack(fill=tk.X)

        tk.Label(bottom, text="Labels").pack(side=tk.LEFT)

        self.label_list = tk.Listbox(bottom, height=2)
        self.label_list.pack(side=tk.LEFT, padx=5)

        for l in self.labels:
            self.label_list.insert(tk.END, l)

        tk.Button(bottom, text="Add Label", command=self.create_label).pack(side=tk.LEFT)
        tk.Button(bottom, text="Edit Label", command=self.edit_label).pack(side=tk.LEFT)
        tk.Button(bottom, text="Delete Label", command=self.delete_label).pack(side=tk.LEFT)

        tk.Button(bottom, text="Apply Label", command=self.apply_selected_label).pack(side=tk.RIGHT)

    # ================= FILE MANAGEMENT =================
    def load_folder(self):
        folder = filedialog.askdirectory()
        if not folder:
            return

        self.folder = folder
        self.text_files = [f for f in os.listdir(folder) if f.endswith(".txt")]

        self.file_list.delete(0, tk.END)
        for f in self.text_files:
            self.file_list.insert(tk.END, f)

        if self.text_files:
            self.load_file(0)

    def select_file(self, _):
        sel = self.file_list.curselection()
        if sel:
            self.load_file(sel[0])

    def load_file(self, idx):
        self.current_idx = idx
        self.current_file = self.text_files[idx]

        self.text.delete("1.0", tk.END)
        self.text.tag_delete(*self.text.tag_names())
        self.annotations.clear()

        with open(os.path.join(self.folder, self.current_file), encoding="utf-8") as f:
            self.text.insert(tk.END, f.read())

        self.load_json()
        self.refresh_ann_list()

    def prev_file(self):
        if self.current_idx > 0:
            self.load_file(self.current_idx - 1)

    def next_file(self):
        if self.current_idx < len(self.text_files) - 1:
            self.load_file(self.current_idx + 1)

    # ================= LABEL MANAGEMENT =================
    def create_label(self):
        name = simpledialog.askstring("Label", "Label name:")
        color = simpledialog.askstring("Color", "Hex color (#aabbcc):")
        if name:
            self.labels[name] = color or "#cccccc"
            self.label_list.insert(tk.END, name)

    def edit_label(self):
        sel = self.label_list.curselection()
        if not sel:
            return
        old = self.label_list.get(sel)
        new = simpledialog.askstring("Edit Label", "New name:", initialvalue=old)
        if new:
            self.labels[new] = self.labels.pop(old)
            self.label_list.delete(sel)
            self.label_list.insert(sel, new)
            self.redraw()

    def delete_label(self):
        sel = self.label_list.curselection()
        if not sel:
            return
        label = self.label_list.get(sel)
        if messagebox.askyesno("Confirm", f"Delete label '{label}'?"):
            self.labels.pop(label)
            self.label_list.delete(sel)
            self.annotations = [a for a in self.annotations if a["label"] != label]
            self.redraw()

    def apply_selected_label(self):
        sel = self.label_list.curselection()
        if sel:
            self.add_annotation(self.label_list.get(sel))

    # ================= ANNOTATIONS =================
    def add_annotation(self, label):
        try:
            s = self.text.index("sel.first")
            e = self.text.index("sel.last")
        except:
            messagebox.showwarning("Selection", "Select text first")
            return

        start = self.text.count("1.0", s, "chars")[0]
        end = self.text.count("1.0", e, "chars")[0]

        ann = {
            "label": label,
            "start": start,
            "end": end,
            "text": self.text.get(s, e)
        }
        self.annotations.append(ann)
        self.redraw()

    def edit_annotation(self):
        sel = self.ann_list.curselection()
        if not sel:
            return
        ann = self.annotations[sel[0]]
        new_label = simpledialog.askstring("Edit Annotation", "New label:", initialvalue=ann["label"])
        if new_label in self.labels:
            ann["label"] = new_label
            self.redraw()

    def delete_annotation(self):
        sel = self.ann_list.curselection()
        if sel:
            self.annotations.pop(sel[0])
            self.redraw()

    def redraw(self):
        self.text.tag_delete(*self.text.tag_names())
        self.refresh_ann_list()

        for a in self.annotations:
            s = f"1.0+{a['start']}c"
            e = f"1.0+{a['end']}c"
            tag = f"{a['label']}_{a['start']}"
            self.text.tag_add(tag, s, e)
            self.text.tag_config(tag, background=self.labels[a["label"]])

    # ================= SEARCH + COLOR LIST =================
    def refresh_ann_list(self):
        self.ann_list.delete(0, tk.END)
        q = self.search_var.get().lower()

        for a in self.annotations:
            if q in a["label"].lower() or q in a["text"].lower():
                idx = self.ann_list.size()
                self.ann_list.insert(tk.END, f"{a['label']} | {a['text']}")
                self.ann_list.itemconfig(idx, bg=self.labels[a["label"]])

    # ================= SAVE / LOAD =================
    def save_json(self):
        path = os.path.join(ANN, self.current_file + ".json")

        if os.path.exists(path):
            shutil.copy(
                path,
                os.path.join(BACKUP, self.current_file + datetime.now().strftime("_%H%M%S.json"))
            )

        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "file": self.current_file,
                "annotations": self.annotations
            }, f, indent=4)

        messagebox.showinfo("Saved", f"Annotations saved for {self.current_file}")

    def load_json(self):
        path = os.path.join(ANN, self.current_file + ".json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.annotations = json.load(f)["annotations"]

    # ================= SUMMARY =================
    def export_summary(self):
        stats = defaultdict(list)
        for a in self.annotations:
            stats[a["label"]].append(a["end"] - a["start"])

        summary = {
            "file": self.current_file,
            "label_counts": {k: len(v) for k, v in stats.items()},
            "span_lengths": stats
        }

        with open(os.path.join(SUMMARY, self.current_file + "_summary.json"), "w") as f:
            json.dump(summary, f, indent=4)

        messagebox.showinfo("Exported", "Summary statistics exported successfully")

    # ================= STATS =================
    def show_stats(self):
        c = Counter(a["label"] for a in self.annotations)
        msg = "\n".join(f"{k}: {v}" for k, v in c.items())
        messagebox.showinfo("Statistics", msg or "No annotations")

    # ================= SHORTCUTS =================
    def bind_shortcuts(self):
        self.root.bind("<Control-s>", lambda e: self.save_json())
        self.root.bind("<Control-e>", lambda e: self.export_summary())

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    NLPLabelingTool().run()
