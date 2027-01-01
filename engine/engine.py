# -*- coding: utf-8 -*-
"""Python3Dエンジン 本体（engine.py）

このファイルが「エンジン」の心臓部です。
モデラー・ゲーム・テクスチャ実験など、全部のプログラムがこれを使います。

役割は大きく3つ：
  1. 窓を開けて、GPU（moderngl）に描画させる
  2. 箱モデルのデータ（JSON）を読み込んで、頂点データに変換する
  3. カメラ（ドラッグ回転・ホイールズーム）と当たり判定の道具を提供する

中身は moderngl の配線が中心なので、今はブラックボックスでOK。
触るなら、色・カメラ初期値などの「数値」からどうぞ。
"""

import json
import math
import os

import numpy as np

# ============================================================
# ★数値で遊べる場所
# ============================================================
BACKGROUND = (0.07, 0.09, 0.13)  # 背景色（紺色。0〜1のRGB）
DEFAULT_FOV = 50                 # 画角（大きいほど広角で歪む）

# 面ごとの明るさ（光源計算の代わり。上が1.0で一番明るい）
FACE_SHADES = [0.8, 0.8, 0.7, 0.7, 1.00, 0.40]  # 奥,手前,左,右,上,下


# ============================================================
# モデルデータの読み込み
# ============================================================
def load_model(path):
    """モデルJSONファイルを読み込んで、箱のリスト（辞書のリスト）を返す。

    1箱分のデータ形式：
      center : [x, y, z]        中心の位置
      size   : [幅, 高さ, 奥行]
      color  : [r, g, b]        0〜1
      rot    : [x, y, z]        回転（度）※無ければ省略可
      shear  : [x方向, z方向, y方向]  せん断※省略可
               x方向：上にいくほど x へずれる / z方向：上にいくほど z へずれる
               y方向：横（x）にいくほど y へずれる（屋根の坂のような傾き）
      textures: {"all": "ファイル名.png", "+z": "看板.png"}
               テクスチャ（面ごと指定）※省略可（assets/textures 内のPNG）
               "all" は全面の下地、"+z" のような面キーはその面だけの上書き。
               面キー："+x" 右 / "-x" 左 / "+y" 上 / "-y" 下 / "+z" 手前 / "-z" 奥
               例）看板：{"all": "wood.png", "+z": "sign.png"}
                   → 表（手前）だけ看板絵、他の面は木目になる
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["boxes"]


def save_model(path, boxes, name="model"):
    """箱のリストをモデルJSONとして保存する（モデラーが使う）。

    書式は「1箱＝1行」。箱の数が多くても全体を見渡しやすく、
    手で書き換える時も目的の箱を探しやすい（v0.7で変更。
    それまでは indent=2 の細かく改行する書式だった）。
    読み込み（load_model）は書式を問わないので、旧書式のファイルも
    そのまま読める。
    """
    lines = [json.dumps(b, ensure_ascii=False, sort_keys=True)
             for b in boxes]
    body = ",\n  ".join(lines) if lines else ""
    text = ('{\n  "name": ' + json.dumps(name, ensure_ascii=False)
            + ',\n  "boxes": [\n  ' + body + '\n  ]\n}\n')
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# ============================================================
# 座標変換（行列）まわり
# ============================================================
def _rot_x(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype="f4")


def _rot_y(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype="f4")


def _rot_z(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype="f4")


def box_corners_world(box):
    """箱1個の8頂点を、せん断→回転→移動の順で変換して返す。

    変換の順番：
      1. 箱のローカル頂点（中心が原点、±size/2）
      2. せん断：yに比例して x / z をずらす（平行四辺形化）
      3. 回転：X→Y→Z の順に回転行列を掛ける
      4. 移動：center を足す
    """
    sx, sy, sz = (v / 2 for v in box["size"])
    corners = np.array([
        [-sx, -sy, -sz], [sx, -sy, -sz], [sx, sy, -sz], [-sx, sy, -sz],
        [-sx, -sy, sz], [sx, -sy, sz], [sx, sy, sz], [-sx, sy, sz],
    ], dtype="f4")

    # せん断（shear: [x方向, z方向, y方向]、元の座標を基準にずらす）
    sh = list(box.get("shear", [0, 0])) + [0, 0, 0]
    shx, shz, shy = sh[0], sh[1], sh[2]
    if shx or shz or shy:
        orig = corners.copy()
        corners[:, 0] += shx * orig[:, 1]  # 上にいくほど x へ
        corners[:, 2] += shz * orig[:, 1]  # 上にいくほど z へ
        corners[:, 1] += shy * orig[:, 0]  # 横（x）にいくほど y へ（縦のせん断）

    # 回転（rot: [x, y, z] 度）
    rx, ry, rz = box.get("rot", [0, 0, 0])
    if rx:
        corners = corners @ _rot_x(rx).T
    if ry:
        corners = corners @ _rot_y(ry).T
    if rz:
        corners = corners @ _rot_z(rz).T

    # 移動
    corners += np.array(box["center"], dtype="f4")
    return corners


def _euler_matrix(rot_deg):
    """回転 [x, y, z]（度）→ 3x3 回転行列。

    箱の回転と同じく X→Y→Z の順に適用する合成
    （行列としては Rz・Ry・Rx、つまり X の回転が最初に効く）。
    """
    rx, ry, rz = rot_deg
    m = np.eye(3, dtype="f4")
    if rx:
        m = _rot_x(rx) @ m
    if ry:
        m = _rot_y(ry) @ m
    if rz:
        m = _rot_z(rz) @ m
    return m


def object_world_transform(obj):
    """物の「世界での回転行列」と「世界での位置」を返す（v0.5で追加）。

    親（parent）がいる物は、親の変換の中に自分の変換を合成する。
    これが階層（親子）構造の心臓部：
      世界の回転 ＝ 親の回転 × 自分の回転
      世界の位置 ＝ 親の位置 ＋（親の回転 × 自分の位置）
    親をたどる再帰なので、親→子→孫の3段重ねでもそのまま効く。
    """
    rot = obj["rot"] if obj.get("rot") is not None \
        else [0, obj.get("rot_y", 0), 0]
    m = _euler_matrix(rot)
    p = np.array(obj["pos"], dtype="f4")
    parent = obj.get("parent")
    if parent is not None:
        pm, pp = object_world_transform(parent)
        p = pp + p @ pm.T  # 自分の位置を親の回転で回してから親の位置を足す
        m = pm @ m         # 回転は「親 × 自分」の順で合成
    return m, p


# 箱の面の定義（頂点番号の並びと、面の向き）
FACES = [
    (0, 1, 2, 3),  # 奥（-z）
    (5, 4, 7, 6),  # 手前（+z）
    (4, 0, 3, 7),  # 左（-x）
    (1, 5, 6, 2),  # 右（+x）
    (3, 2, 6, 7),  # 上（+y）
    (4, 5, 1, 0),  # 下（-y）
]
FACE_UV = [(0, 0), (1, 0), (1, 1), (0, 1)]  # 旧・共通UV（現在は下の面別UVを使用）

# 面の名前（FACES と同じ順番：奥, 手前, 左, 右, 上, 下）
# テクスチャの面指定（textures の面キー）はこの名前で書く
FACE_KEYS = ["-z", "+z", "-x", "+x", "+y", "-y"]

# 面ごとのUV（外側から見て文字が鏡像にならないよう、面ごとに調整したもの）
# FACES と同じ順番：奥, 手前, 左, 右, 上, 下
FACE_UVS = [
    [(1, 0), (0, 0), (0, 1), (1, 1)],  # 奥（-z）
    [(1, 0), (0, 0), (0, 1), (1, 1)],  # 手前（+z）
    [(1, 0), (0, 0), (0, 1), (1, 1)],  # 左（-x）
    [(1, 0), (0, 0), (0, 1), (1, 1)],  # 右（+x）
    [(0, 1), (1, 1), (1, 0), (0, 0)],  # 上（+y）
    [(0, 0), (1, 0), (1, 1), (0, 1)],  # 下（-y）
]


def _mesh_from_entries(entries):
    """（頂点8個・色・テクスチャ指定）のリストからGPU送信用データを組む。

    戻り値： {テクスチャ名: (頂点配列, インデックス配列)}
    テクスチャごとに分けるのは、描画時にテクスチャを切り替えるため。
    頂点1個 = 位置3 + 色3 + UV2 = 8個の float。

    テクスチャ指定（textures）は面ごとに解決する（v0.6で刷新）：
      その面のキー（"+z" など）があればそれ、無ければ "all"、
      どちらも無ければテクスチャ無し（None = 白）。
    """
    groups = {}
    for corners, color, textures in entries:
        for face, uvs, shade, key in zip(FACES, FACE_UVS, FACE_SHADES,
                                         FACE_KEYS):
            tex = None
            if textures:
                tex = textures.get(key, textures.get("all"))
            verts, indices = groups.setdefault(tex, ([], []))
            base = len(verts) // 8
            for i, (u, v) in zip(face, uvs):
                x, y, z = corners[i]
                verts += [x, y, z,
                          color[0] * shade, color[1] * shade, color[2] * shade,
                          u, v]
            indices += [base, base + 1, base + 2, base, base + 2, base + 3]
    return {tex: (np.array(v, dtype="f4"), np.array(i, dtype="i4"))
            for tex, (v, i) in groups.items()}


def build_mesh(boxes):
    """箱リストをGPU送信用の頂点データに変換する。"""
    return _mesh_from_entries(
        [(box_corners_world(b), b.get("color", [1, 1, 1]), b.get("textures"))
         for b in boxes])


# ============================================================
# カメラの行列（modeling_v0 から移植）
# ============================================================
def perspective(fov_deg, aspect, near=0.1, far=200.0):
    f = 1.0 / math.tan(math.radians(fov_deg) / 2)
    m = np.zeros((4, 4), dtype="f4")
    m[0, 0] = f / aspect
    m[1, 1] = f
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = 2 * far * near / (near - far)
    m[3, 2] = -1  # ←これがパース（遠近感）を生む行
    return m


def view_matrix(yaw_deg, pitch_deg, distance, target):
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    eye = np.array([
        distance * math.cos(pitch) * math.sin(yaw),
        distance * math.sin(pitch),
        distance * math.cos(pitch) * math.cos(yaw),
    ]) + np.array(target, dtype="f4")
    forward = np.array(target, dtype="f4") - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    m = np.eye(4, dtype="f4")
    m[0, :3], m[1, :3], m[2, :3] = right, up, -forward
    m[:3, 3] = -np.array([right @ eye, up @ eye, -forward @ eye])
    return m


# ============================================================
# 当たり判定（軸平行ボックス同士：AABB）
# ============================================================
def aabb_hit(center1, size1, center2, size2):
    """2つの箱（回転なし）が重なっているか判定する。

    中心同士の距離が、サイズ合計の半分より小さければ重なっている。
    車とコイン、車と壁、みたいな単純な判定用。
    """
    return all(abs(center1[i] - center2[i]) * 2 < (size1[i] + size2[i])
               for i in range(3))


# ============================================================
# シェーダー（GPUに渡す小さなプログラム）
# ============================================================
VERTEX_SHADER = """
#version 330
uniform mat4 mvp;
in vec3 in_pos;
in vec3 in_color;
in vec2 in_uv;
out vec3 v_color;
out vec2 v_uv;
void main() {
    gl_Position = mvp * vec4(in_pos, 1.0);
    v_color = in_color;
    v_uv = in_uv;
}
"""

FRAGMENT_SHADER = """
#version 330
uniform sampler2D tex;
in vec3 v_color;
in vec2 v_uv;
out vec4 f_color;
void main() {
    // 頂点の色 × テクスチャの色（テクスチャ無し箱は白テクスチャなので色だけになる）
    f_color = vec4(v_color, 1.0) * texture(tex, v_uv);
}
"""

# 枠線専用のシェーダー（選択中の箱を白線で囲うために使う）
LINE_VERTEX_SHADER = """
#version 330
uniform mat4 mvp;
in vec3 in_pos;
void main() {
    gl_Position = mvp * vec4(in_pos, 1.0);
}
"""

LINE_FRAGMENT_SHADER = """
#version 330
uniform vec3 color;
out vec4 f_color;
void main() {
    f_color = vec4(color, 1.0);
}
"""

# 箱の辺（頂点番号のペア×12本）
EDGES = [(0, 1), (1, 2), (2, 3), (3, 0),
         (4, 5), (5, 6), (6, 7), (7, 4),
         (0, 4), (1, 5), (2, 6), (3, 7)]


# ============================================================
# エンジン本体
# ============================================================
class Engine:
    """窓・カメラ・描画をまとめたクラス。

    使い方：
        eng = Engine("タイトル")
        car = eng.spawn(boxes, pos=[0, 0, 0])   # 物を置く
        while eng.poll():                        # 入力と窓の処理
            car["pos"][0] += 0.1                 # 物を動かす
            eng.draw()                           # 描く
    """

    def __init__(self, title="Python3Dエンジン", width=960, height=640,
                 texture_dir=None):
        import moderngl
        import pygame

        self.pygame = pygame
        self.moderngl = moderngl
        self.texture_dir = texture_dir  # テクスチャ画像の置き場

        pygame.init()
        pygame.display.set_mode((width, height),
                                pygame.OPENGL | pygame.DOUBLEBUF)
        pygame.display.set_caption(title)
        self.ctx = moderngl.create_context()
        self.ctx.enable(moderngl.DEPTH_TEST)

        self.prog = self.ctx.program(vertex_shader=VERTEX_SHADER,
                                     fragment_shader=FRAGMENT_SHADER)
        self.prog["tex"].value = 0

        # 枠線専用プログラム（選択中の箱の輪郭表示で使う）
        self.line_prog = self.ctx.program(vertex_shader=LINE_VERTEX_SHADER,
                                          fragment_shader=LINE_FRAGMENT_SHADER)
        self._mvp_bytes = None  # draw() が計算した行列を枠線描画と共有する

        # 枠線で囲みたい箱があれば、draw() の前にここへ入れる（無ければ None）
        self.outline_box = None
        self.outline_color = (1.0, 1.0, 1.0)

        # テクスチャのキャッシュ（名前→GPUテクスチャ）。None は真っ白1x1
        self._textures = {None: self.ctx.texture((1, 1), 4,
                                                 bytes([255, 255, 255, 255]))}

        self.objects = []  # spawn された物のリスト

        # 頂点データのキャッシュ（v0.8）：{物のid: (指紋, GPU送信用データ)}
        # 動いていない物は前回の頂点を使い回す（_object_groups を参照）
        self._mesh_cache = {}

        # カメラ（ドラッグで回転、ホイールでズーム、注視点は cam_target）
        self.yaw, self.pitch, self.distance = 35.0, 25.0, 10.0
        self.cam_target = [0.0, 0.0, 0.0]
        self._dragging = False
        self.keys = None  # poll() のたびに「今押されているキー」が入る

    # ---------- 物の配置 ----------
    def spawn(self, boxes, pos=(0, 0, 0), rot_y=0, rot=None, parent=None):
        """箱リストを1つの「物」として世界に置く。

        戻り値の辞書の pos / rot_y / rot を書き換えると、その物が動く。

        v0.5で追加：
          rot=[x, y, z] … Y軸以外の回転も持てる（度）。渡した物は
                          rot_y ではなく rot で回る。
          parent=物     … 親を指定すると pos / rot は「親から見た位置・
                          回転」になり、親が動く・回ると子も付いてくる
                          （階層構造。タイヤやステアリング用）。
        """
        obj = {"boxes": boxes, "pos": list(pos), "rot_y": rot_y,
               "rot": list(rot) if rot is not None else None,
               "parent": parent}
        self.objects.append(obj)
        return obj

    def clear_objects(self):
        self.objects.clear()
        self._mesh_cache.clear()

    # ---------- テクスチャ ----------
    def _get_texture(self, name):
        if name in self._textures:
            return self._textures[name]
        path = os.path.join(self.texture_dir, name)
        surf = self.pygame.image.load(path)
        data = self.pygame.image.tostring(surf, "RGBA", True)  # 上下反転して送る
        tex = self.ctx.texture(surf.get_size(), 4, data)
        self._textures[name] = tex
        return tex

    # ---------- 入力 ----------
    def poll(self):
        """窓のイベント処理。False が返ったら終了合図。"""
        pygame = self.pygame
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                return False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._dragging = True
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self._dragging = False
            elif event.type == pygame.MOUSEMOTION and self._dragging:
                self.yaw -= event.rel[0] * 0.4
                self.pitch = max(-85, min(85, self.pitch + event.rel[1] * 0.4))
            elif event.type == pygame.MOUSEWHEEL:
                self.distance = max(2.0, min(60.0, self.distance - event.y * 0.8))
        self.keys = pygame.key.get_pressed()
        return True

    def key_down(self, key_name):
        """キーが押されているか。key_name は pygame の定数名（例 "K_w"）。"""
        return bool(self.keys[getattr(self.pygame, key_name)])

    # ---------- 描画 ----------
    def _object_entries(self, obj, m, p):
        """1つの物の箱を世界座標の頂点に変換して返す。

        世界変換（回転行列 m と位置 p）は呼び出し側が
        object_world_transform で求めて渡す。
        """
        entries = []
        for box in obj["boxes"]:
            corners = box_corners_world(box) @ m.T + p
            entries.append((corners, box.get("color", [1, 1, 1]),
                            box.get("textures")))
        return entries

    def _world_entries(self):
        """全オブジェクトの箱を世界座標の頂点に変換して返す（v0.5で刷新）。

        物ごとに世界変換（回転行列と位置）を求め、箱の頂点に丸ごと
        かける。親子も3軸回転も、この合成でまとめて処理される。
        """
        entries = []
        for obj in self.objects:
            m, p = object_world_transform(obj)
            entries += self._object_entries(obj, m, p)
        return entries

    @staticmethod
    def _object_signature(obj, m, p):
        """物の「前回から変わっていないか」を判定するための指紋。

        世界変換（親の動きも合成済み）と、箱の中身（位置・大きさ・
        色・回転・せん断・テクスチャ指定）と、面の明るさ設定から作る。
        値そのものを見るので、箱を直接書き換えた場合も検出できる。
        """
        def box_sig(b):
            tex = b.get("textures")
            return (
                tuple(b["center"]), tuple(b["size"]),
                tuple(b.get("color", (1, 1, 1))),
                tuple(b["rot"]) if b.get("rot") is not None else None,
                tuple(b["shear"]) if b.get("shear") is not None else None,
                tuple(sorted(tex.items())) if tex else None,
            )
        return (m.tobytes(), p.tobytes(), tuple(FACE_SHADES),
                tuple(box_sig(b) for b in obj["boxes"]))

    def _object_groups(self, obj):
        """1つの物のGPU送信用データを返す（v0.8でキャッシュ追加）。

        前回の描画から物が動いておらず、箱も変わっていなければ、
        前回作った頂点データをそのまま使い回す。動いた物だけを
        作り直すので、静かなシーンほど速くなる。
        """
        m, p = object_world_transform(obj)
        sig = self._object_signature(obj, m, p)
        hit = self._mesh_cache.get(id(obj))
        if hit is not None and hit[0] == sig:
            return hit[1]
        groups = _mesh_from_entries(self._object_entries(obj, m, p))
        self._mesh_cache[id(obj)] = (sig, groups)
        return groups

    def draw(self):
        """現在のオブジェクト一覧を描画する。

        v0.8：物ごとに頂点データをキャッシュし、動いていない物は
        前回のデータを使い回す（_object_groups）。描画は物→テクスチャ
        の順に回すが、奥行きテストが効いているので見た目は変わらない。
        """
        moderngl = self.moderngl

        w, h = self.pygame.display.get_window_size()
        mvp = perspective(DEFAULT_FOV, w / h) @ view_matrix(
            self.yaw, self.pitch, self.distance, self.cam_target)
        self._mvp_bytes = mvp.T.astype("f4").tobytes()
        self.prog["mvp"].write(self._mvp_bytes)

        self.ctx.clear(*BACKGROUND)
        live_ids = set()
        for obj in self.objects:
            live_ids.add(id(obj))
            for tex_name, (verts, indices) in self._object_groups(obj).items():
                vbo = self.ctx.buffer(verts.tobytes())
                ibo = self.ctx.buffer(indices.tobytes())
                vao = self.ctx.vertex_array(
                    self.prog, [(vbo, "3f 3f 2f", "in_pos", "in_color", "in_uv")], ibo)
                self._get_texture(tex_name).use(0)
                vao.render(moderngl.TRIANGLES)
                vao.release()
                vbo.release()
                ibo.release()
        # 消えた物のキャッシュは捨てる
        for key in list(self._mesh_cache):
            if key not in live_ids:
                del self._mesh_cache[key]
        # 枠線指定があれば、画面更新の直前に重ねて描く
        if self.outline_box is not None:
            self._render_outline(self.outline_box, self.outline_color)
        self.pygame.display.flip()

    def _render_outline(self, box, color):
        """箱の輪郭を線で描く（draw() の中から、画面更新の直前に呼ばれる）。

        選択中の箱の表示などに使う。呼び出し側で箱を少し大きくしておくと
        表面と線が重なってチラつかない。
        """
        corners = box_corners_world(box)
        verts = []
        for a, b in EDGES:
            verts += corners[a].tolist() + corners[b].tolist()
        vbo = self.ctx.buffer(np.array(verts, dtype="f4").tobytes())
        vao = self.ctx.vertex_array(self.line_prog, [(vbo, "3f", "in_pos")])
        self.line_prog["mvp"].write(self._mvp_bytes)
        self.line_prog["color"].value = tuple(color)
        vao.render(self.moderngl.LINES)
        vao.release()
        vbo.release()

    def set_caption(self, text):
        self.pygame.display.set_caption(text)
