# -*- coding: utf-8 -*-
"""ゲーム作りのテンプレート（template.py）— 機能カタログ付き

新しいゲームを作り始める時は、このファイルをコピーして名前を変え、
中身を書き換えていくのが一番早いです。

このファイル自体もそのまま実行できます。実行すると「全部入りの見本」
が出ます：

  ・地面と、いろいろな箱の置き方（色／テクスチャ全面／面ごと）
  ・モデルファイル（JSON）の読み込み
  ・親子構造（土台の上で回る箱）
  ・キーで動かせるプレイヤー箱（当たると色が変わる）

操作：
  W A S D      プレイヤー箱を動かす（A D は向きも変わる）
  ドラッグ     カメラ回転（カメラはプレイヤーを追う）
  ホイール     ズーム
  Esc          終了

置き場所：Python3DEngine/game/ の中（★ここ専用の型です）
実行：いつもの venv で  python game/template.py
"""

import math
import os
import sys

# ============================================================
# おまじない（game/ 直下に置くなら、このまま固定でOK）
#   ROOT        … Python3DEngine フォルダの住所
#   sys.path…   … Python に「部品は ROOT から探して」と教える
# ============================================================
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.engine import Engine, load_model, aabb_hit  # noqa: E402

MODELS = os.path.join(ROOT, "assets", "models")
TEXTURE_DIR = os.path.join(ROOT, "assets", "textures")

# ============================================================
# ★数値で遊べる場所（ゲームの味付けはここに集める）
# ============================================================
PLAYER_SPEED = 6.0    # プレイヤー箱の速さ（m/秒）
PLAYER_TURN = 120.0   # プレイヤー箱の回転の速さ（度/秒）
SPIN_SPEED = 45.0     # 回転台の速さ（度/秒）


def box(center, size, color=None, textures=None, rot=None, shear=None):
    """箱1個分のデータを書くための近道（カタログ用の補助）。

    本来の書き方はこういう辞書：
        {"center": [0, 0.5, 0], "size": [1, 1, 1], "color": [1, 0, 0]}
    center = 中心の位置 [x, y, z]（x=右, y=上, z=手前）
    size   = 大きさ [x方向, y方向, z方向]
    color  = 色 [r, g, b]（0〜1）※省略すると白
    textures = {"all": "wood.png"} のような面ごと指定 ※省略可
    rot    = 回転 [x, y, z]（度）※省略可
    shear  = せん断 [x方向, z方向, y方向] ※省略可
    """
    b = {"center": list(center), "size": list(size)}
    if color is not None:
        b["color"] = list(color)
    if textures is not None:
        b["textures"] = dict(textures)
    if rot is not None:
        b["rot"] = list(rot)
    if shear is not None:
        b["shear"] = list(shear)
    return b


def main():
    eng = Engine("テンプレート（全部入り見本）", texture_dir=TEXTURE_DIR)
    pygame = eng.pygame
    clock = pygame.time.Clock()

    eng.spawn([box([2,0.5,2],[1,1,1],[1,0,0],rot=[0,0,0],shear=[0.5,0.5,0.5])])

    cloud = [box([0,10,0],[3,1,3],[1,1,1])]
    eng.spawn(cloud)

    eng.spawn(load_model(os.path.join(MODELS, "model.json")),pos=[0, 1, 5])

    # ========================================================
    # カタログ① 地面（大きな薄い箱＋草テクスチャ）
    # ========================================================
    ground = [box([0, -0.1, 0], [60, 0.2, 60],
                  textures={"all": "grass.png"})]
    eng.spawn(ground)


    # ========================================================
    # カタログ② 箱の置き方いろいろ（spawn の第1引数は「箱のリスト」）
    # ========================================================
    # 色だけの箱
    eng.spawn([box([3, 0.5, -3], [1, 1, 1], color=[0.9, 0.3, 0.25])])
    # テクスチャ全面（"all" は全面の下地）
    eng.spawn([box([5, 0.5, -3], [1, 1, 1], textures={"all": "wood.png"})])
    # 面ごとテクスチャ（表＝手前 "+z" だけ看板、他は木目）
    eng.spawn([box([3, 1.0, 3], [2, 2, 0.2],
                   textures={"all": "wood.png", "+z": "sign.png"})])
    # 回した箱（rot は [x, y, z] の順、単位は度）
    eng.spawn([box([-3, 0.5, -3], [1, 1, 1], color=[0.3, 0.5, 0.9],
                   rot=[0, 30, 0])])

    # ========================================================
    # カタログ③ モデルファイル（JSON）を読み込んで置く
    #   モデラーで作った .json は load_model で箱リストになる
    # ========================================================
    house = eng.spawn(load_model(os.path.join(MODELS, "showcase.json")),
                      pos=[-8, 0.01, 6])

    # ========================================================
    # カタログ④ 親子構造（親が動くと子も付いてくる）
    #   子の pos / rot は「親から見た位置・回転」になる。
    #   ここでは土台（親）の上で、上の箱（子）が回り続ける。
    #   車のタイヤ・ステアリングも、この仕組みの応用。
    # ========================================================
    pedestal = eng.spawn([box([0, 0.25, 0], [1.6, 0.5, 1.6],
                              color=[0.45, 0.45, 0.5])],
                         pos=[-4, 0, 3])
    spinner = eng.spawn([box([0, 0, 0], [1, 1, 1],
                             textures={"all": "brick.png"})],
                        pos=[0, 1.1, 0], rot=[0, 0, 0], parent=pedestal)

    # ========================================================
    # カタログ⑤ 動かす物（プレイヤー箱）
    #   spawn の戻り値（辞書）の pos / rot_y / rot を書き換えると動く
    # ========================================================
    player = eng.spawn([box([0, 0, 0], [1, 1, 1], color=[0.95, 0.8, 0.2])],
                       pos=[0, 0.5, 0])
    angle = 0.0  # プレイヤーの向き（度）。前は +X 方向が 0°

    # 当たり判定の相手（カタログ②の木箱と同じ場所・大きさ）
    target = {"center": [5, 0.5, -3], "size": [1, 1, 1]}

    # ========================================================
    # メインループの型
    #   poll（入力）→ dt（今回の経過秒）→ 動かす → 描く、の繰り返し
    # ========================================================
    while eng.poll():
        dt = min(clock.tick(60) / 1000.0, 0.05)  # 60fps基準・暴走防止に上限

        # --- 入力 → 向きと移動（キーの名前は pygame の定数名） ---
        if eng.key_down("K_a"):
            angle += PLAYER_TURN * dt
        if eng.key_down("K_d"):
            angle -= PLAYER_TURN * dt
        move = 0.0
        if eng.key_down("K_w"):
            move += PLAYER_SPEED * dt
        if eng.key_down("K_s"):
            move -= PLAYER_SPEED * dt
        # 前は +X。向き angle に対して進む量は cos / -sin（ラボと同じ式）
        player["pos"][0] += math.cos(math.radians(angle)) * move
        player["pos"][2] += -math.sin(math.radians(angle)) * move
        player["rot_y"] = angle

        # --- 時間で勝手に動く物（回転台） ---
        spinner["rot"][1] += SPIN_SPEED * dt

        # --- 当たり判定（aabb_hit：回転なし箱同士の重なり判定） ---
        hit = aabb_hit(player["pos"], [1, 1, 1],
                       target["center"], target["size"])
        # 箱の色は、データ側を書き換えれば次の描画から変わる
        player["boxes"][0]["color"] = [0.95, 0.3, 0.3] if hit \
            else [0.95, 0.8, 0.2]

        # --- カメラをプレイヤーに追従させる ---
        eng.cam_target = [player["pos"][0], 0.5, player["pos"][2]]

        # --- タイトルバーに状態を出す（デバッグの味方） ---
        eng.set_caption(f"テンプレート  向き {angle % 360:5.1f}°"
                        + ("  ← 木箱に当たってる！" if hit else ""))

        eng.draw()

    pygame.quit()


if __name__ == "__main__":
    main()
