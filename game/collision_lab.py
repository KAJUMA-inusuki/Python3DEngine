# -*- coding: utf-8 -*-
"""当たり判定ラボ（collision_lab.py）— 旧方式 vs 壁ずり方式

demo_game.py の当たり判定は「当たったら前の位置に戻す」方式。
これだと壁に斜めに当たった時、壁に沿って進む成分まで止まってしまう。

このラボでは C キーで2方式を切り替えて、同じ壁で比べられる。

  旧方式（demo_game と同じ）: 当たったら前の位置に戻し、速度も落とす
  新方式（壁ずり）          : X方向とZ方向を別々に進める。
                               片方だけ当たったら、もう片方はそのまま進む
                               → 壁に沿ってスーッと滑る

操作：
  W / S        アクセル / ブレーキ・バック
  A / D        ハンドル
  C            当たり判定の方式を切り替え（タイトルバーに表示）
  ドラッグ     カメラ回転（カメラは車を追う）
  Esc          終了

置き場所：Python3DEngine/game/ の中（demo_game.py の隣）
実行：いつもの venv で  python game/collision_lab.py
"""

import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.engine import Engine, load_model, aabb_hit  # noqa: E402

MODELS = os.path.join(ROOT, "assets", "models")
TEXTURE_DIR = os.path.join(ROOT, "assets", "textures")

# ============================================================
# ★数値で遊べる場所（車の味付け。demo_game.py と同じ初期値）
# ============================================================
ACCEL = 14.0        # アクセルの強さ
BRAKE = 20.0        # ブレーキの強さ
MAX_SPEED = 16.0    # 最高速
FRICTION = 0.6      # 何もしない時の減速
STEER = 110.0       # ハンドルの切れ角（度/秒）
HIT_SLOWDOWN = 0.3  # 旧方式で当たった時に速度へ掛ける倍率
SLIDE_SLOWDOWN = 1.0  # 新方式で壁に触れた時に速度へ掛ける倍率
                      # （1.0=減速なし。0.7くらいにすると壁ずりで少し減速）

CAR_SIZE = [2.4, 1.2, 1.2]  # 車の当たり判定の大きさ


def hit_any(pos, obstacles):
    """車が pos にいる時、どれかの障害物と重なるか。"""
    center = [pos[0], 0.6, pos[2]]
    return any(aabb_hit(center, CAR_SIZE, ob["center"], ob["size"])
               for ob in obstacles)


def move_old(pos, dx, dz, obstacles):
    """旧方式：まとめて進んで、当たったら全部戻す。戻り値 (新pos, 当たったか)"""
    new_pos = [pos[0] + dx, pos[1], pos[2] + dz]
    if hit_any(new_pos, obstacles):
        return list(pos), True
    return new_pos, False


def move_slide(pos, dx, dz, obstacles):
    """新方式（壁ずり）：XとZを別々に進める。戻り値 (新pos, 触れたか)

    片方向だけ壁に当たる場合、もう片方向は進めるので
    壁に沿って滑る動きになる。これが「軸分離」という考え方。
    """
    touched = False
    new_pos = list(pos)
    # まず X 方向だけ進めてみる
    trial = [new_pos[0] + dx, new_pos[1], new_pos[2]]
    if hit_any(trial, obstacles):
        touched = True       # X は進めない（その場に留まる）
    else:
        new_pos = trial
    # 次に Z 方向だけ進めてみる
    trial = [new_pos[0], new_pos[1], new_pos[2] + dz]
    if hit_any(trial, obstacles):
        touched = True
    else:
        new_pos = trial
    return new_pos, touched


def main():
    eng = Engine("当たり判定ラボ", texture_dir=TEXTURE_DIR)
    pygame = eng.pygame
    clock = pygame.time.Clock()

    course_boxes = load_model(os.path.join(MODELS, "course.json"))
    eng.spawn(course_boxes)
    car = eng.spawn(load_model(os.path.join(MODELS, "car.json")),
                    pos=[0, 0, 12])
    obstacles = [b for b in course_boxes if b["size"][1] > 0.2]

    speed = 0.0
    angle = 0.0
    mode = "slide"          # 最初は新方式から
    c_was_down = False      # C キーの「押した瞬間」を取るため
    hit_flash_until = 0.0   # 当たった瞬間にタイトルへ印を出す

    while eng.poll():
        dt = min(clock.tick(60) / 1000.0, 0.05)

        # --- C キーで方式切り替え（押しっぱなしで連打にならないように） ---
        c_down = eng.key_down("K_c")
        if c_down and not c_was_down:
            mode = "old" if mode == "slide" else "slide"
        c_was_down = c_down

        # --- 入力 → 車の動き（demo_game.py と同じミニ物理） ---
        if eng.key_down("K_w"):
            speed += ACCEL * dt
        if eng.key_down("K_s"):
            if speed > 0.5:
                speed -= BRAKE * dt
            else:
                speed -= ACCEL * 0.4 * dt
        speed -= speed * FRICTION * dt
        speed = max(-MAX_SPEED * 0.35, min(MAX_SPEED, speed))
        steer_input = (1 if eng.key_down("K_a") else 0) - \
                      (1 if eng.key_down("K_d") else 0)
        if abs(speed) > 0.1:
            angle += steer_input * math.radians(STEER) * dt \
                * (1 if speed > 0 else -1) * min(1.0, abs(speed) / 6.0)

        # 今フレームの移動量
        dx = math.cos(angle) * speed * dt
        dz = -math.sin(angle) * speed * dt

        # --- ここが本題：方式ごとの当たり判定 ---
        if mode == "old":
            car["pos"], hit = move_old(car["pos"], dx, dz, obstacles)
            if hit:
                speed *= HIT_SLOWDOWN
        else:
            car["pos"], hit = move_slide(car["pos"], dx, dz, obstacles)
            if hit:
                speed *= SLIDE_SLOWDOWN
        if hit:
            hit_flash_until = time.time() + 0.3
        car["rot_y"] = math.degrees(angle)

        eng.cam_target = [car["pos"][0], 0.5, car["pos"][2]]

        mode_name = "新方式：壁ずり" if mode == "slide" else "旧方式：当たったら戻る"
        mark = "  ← 当たった！" if time.time() < hit_flash_until else ""
        eng.set_caption(f"当たり判定ラボ [{mode_name}] Cキーで切替{mark}")

        eng.draw()

    pygame.quit()


if __name__ == "__main__":
    main()
