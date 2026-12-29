import math
import os
import tkinter as tk
from tkinter import filedialog, messagebox


def parse_mtl(mtl_path):
    materials = {}
    current = None
    if not os.path.exists(mtl_path):
        return materials
    with open(mtl_path, "r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            if cmd == "newmtl" and len(parts) >= 2:
                current = " ".join(parts[1:])
                materials[current] = {"kd": (0.7, 0.7, 0.7)}
            elif cmd == "kd" and current is not None and len(parts) >= 4:
                r = max(0.0, min(1.0, float(parts[1])))
                g = max(0.0, min(1.0, float(parts[2])))
                b = max(0.0, min(1.0, float(parts[3])))
                materials[current]["kd"] = (r, g, b)
    return materials


def parse_obj_with_mtl(obj_path):
    vertices = []
    faces = []
    materials = {}
    current_mtl = None
    base_dir = os.path.dirname(os.path.abspath(obj_path))

    with open(obj_path, "r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            cmd = parts[0].lower()
            if cmd == "mtllib" and len(parts) >= 2:
                mtl_name = " ".join(parts[1:])
                mtl_path = os.path.join(base_dir, mtl_name)
                materials.update(parse_mtl(mtl_path))
            elif cmd == "usemtl" and len(parts) >= 2:
                current_mtl = " ".join(parts[1:])
            elif cmd == "v" and len(parts) >= 4:
                x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
                vertices.append((x, y, z))
            elif cmd == "f" and len(parts) >= 4:
                idx_list = []
                for token in parts[1:]:
                    v_str = token.split("/")[0]
                    if not v_str:
                        continue
                    v_idx = int(v_str)
                    if v_idx < 0:
                        v_idx = len(vertices) + v_idx
                    else:
                        v_idx = v_idx - 1
                    if 0 <= v_idx < len(vertices):
                        idx_list.append(v_idx)
                if len(idx_list) >= 3:
                    faces.append((idx_list, current_mtl))

    if vertices:
        cx = sum(v[0] for v in vertices) / len(vertices)
        cy = sum(v[1] for v in vertices) / len(vertices)
        cz = sum(v[2] for v in vertices) / len(vertices)
        max_r = max(
            math.sqrt((v[0] - cx) ** 2 + (v[1] - cy) ** 2 + (v[2] - cz) ** 2)
            for v in vertices
        )
        scale = 120.0 / max_r if max_r > 1e-6 else 100.0
        vertices = [((v[0] - cx) * scale, (v[1] - cy) * scale, (v[2] - cz) * scale) for v in vertices]

    return vertices, faces, materials


def kd_to_hex(kd):
    r = max(0, min(255, int(round(kd[0] * 255))))
    g = max(0, min(255, int(round(kd[1] * 255))))
    b = max(0, min(255, int(round(kd[2] * 255))))
    return f"#{r:02x}{g:02x}{b:02x}"


def rotate_pt(pt, ax, ay, az):
    x, y, z = pt
    rx, ry, rz = math.radians(ax), math.radians(ay), math.radians(az)

    y1 = y * math.cos(rx) - z * math.sin(rx)
    z1 = y * math.sin(rx) + z * math.cos(rx)

    x2 = x * math.cos(ry) + z1 * math.sin(ry)
    z2 = -x * math.sin(ry) + z1 * math.cos(ry)

    x3 = x2 * math.cos(rz) - y1 * math.sin(rz)
    y3 = x2 * math.sin(rz) + y1 * math.cos(rz)
    return (x3, y3, z2)


class ObjMtlViewer:
    def __init__(self, root, initial_obj="scene.obj"):
        self.root = root
        self.root.title("Просмотр 3D модели (.obj + .mtl)")
        self.root.geometry("1000x680")

        self.ax = 25.0
        self.ay = -35.0
        self.az = 0.0
        self.zoom = 1.0
        self.last_mouse = None
        self.show_edges = tk.BooleanVar(value=True)

        self.vertices = []
        self.faces = []
        self.materials = {}
        self.current_file = initial_obj

        top = tk.Frame(root, padx=8, pady=6)
        top.pack(side=tk.TOP, fill=tk.X)

        tk.Button(top, text="Открыть OBJ...", command=self.open_obj).pack(side=tk.LEFT, padx=4)
        tk.Checkbutton(top, text="Ребра", variable=self.show_edges, command=self.draw).pack(side=tk.LEFT, padx=8)

        for label, axis in [("X", 0), ("Y", 1), ("Z", 2)]:
            tk.Label(top, text=f"{label}:").pack(side=tk.LEFT, padx=(6, 1))
            tk.Button(top, text="+", width=2, command=lambda a=axis: self.turn(a, 15)).pack(side=tk.LEFT)
            tk.Button(top, text="-", width=2, command=lambda a=axis: self.turn(a, -15)).pack(side=tk.LEFT)

        tk.Button(top, text="Сброс", command=self.reset).pack(side=tk.LEFT, padx=8)

        self.info_label = tk.Label(top, text="", fg="#334155")
        self.info_label.pack(side=tk.RIGHT, padx=6)

        self.canvas = tk.Canvas(root, bg="white")
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.canvas.bind("<Button-1>", self.on_down)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<MouseWheel>", self.on_wheel)

        if os.path.exists(initial_obj):
            self.load_file(initial_obj)
        else:
            self.draw()

    def open_obj(self):
        path = filedialog.askopenfilename(
            title="Выберите OBJ файл",
            filetypes=[("Wavefront OBJ", "*.obj"), ("Все файлы", "*.*")]
        )
        if path:
            self.load_file(path)

    def load_file(self, path):
        try:
            self.vertices, self.faces, self.materials = parse_obj_with_mtl(path)
            self.current_file = os.path.basename(path)
            self.info_label.config(text=f"Файл: {self.current_file} | Материалов: {len(self.materials)}")
            self.draw()
        except Exception as e:
            messagebox.showerror("Ошибка загрузки", str(e))

    def turn(self, axis, deg):
        if axis == 0:
            self.ax = (self.ax + deg) % 360
        elif axis == 1:
            self.ay = (self.ay + deg) % 360
        else:
            self.az = (self.az + deg) % 360
        self.draw()

    def reset(self):
        self.ax = 25.0
        self.ay = -35.0
        self.az = 0.0
        self.zoom = 1.0
        self.draw()

    def on_down(self, event):
        self.last_mouse = (event.x, event.y)

    def on_drag(self, event):
        if self.last_mouse:
            dx = event.x - self.last_mouse[0]
            dy = event.y - self.last_mouse[1]
            self.ay = (self.ay + dx * 0.5) % 360
            self.ax = (self.ax + dy * 0.5) % 360
            self.last_mouse = (event.x, event.y)
            self.draw()

    def on_wheel(self, event):
        if event.delta > 0:
            self.zoom = min(3.0, self.zoom * 1.1)
        else:
            self.zoom = max(0.3, self.zoom / 1.1)
        self.draw()

    def draw(self):
        self.canvas.delete("all")
        w = self.canvas.winfo_width() or 960
        h = self.canvas.winfo_height() or 580
        cx, cy = w / 2.0, h / 2.0

        if not self.vertices:
            self.canvas.create_text(cx, cy, text="Нажмите «Открыть OBJ...» для загрузки модели", font=("Arial", 12), fill="gray")
            return

        rot_verts = [rotate_pt(v, self.ax, self.ay, self.az) for v in self.vertices]
        proj_verts = [(cx + x * self.zoom, cy - y * self.zoom, z) for x, y, z in rot_verts]

        face_items = []
        for idx_list, mtl_name in self.faces:
            avg_z = sum(proj_verts[i][2] for i in idx_list) / len(idx_list)
            kd = self.materials.get(mtl_name, {}).get("kd", (0.75, 0.75, 0.75))
            face_items.append((avg_z, idx_list, kd_to_hex(kd)))

        face_items.sort(key=lambda item: item[0])

        outline_col = "#1e293b" if self.show_edges.get() else ""
        for _, idx_list, fill_col in face_items:
            coords = []
            for i in idx_list:
                coords.extend([proj_verts[i][0], proj_verts[i][1]])
            self.canvas.create_polygon(coords, fill=fill_col, outline=outline_col, width=1)


if __name__ == "__main__":
    root = tk.Tk()
    ObjMtlViewer(root)
    root.mainloop()
