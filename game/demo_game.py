# -*- coding: utf-8 -*-
"""ゲームデモ（demo_game.py）— コイン集めドライブ

Python3Dエンジンで作った「簡単なゲーム」の見本。
モデラー形式のモデル（car.json / course.json）を読み込んで動かしている。
車の動きは簡易版：アクセル・ブレーキ・ハンドル・摩擦だけのミニ物理。

操作：
  W / S        アクセル / ブレーキ・バック
  A / D        ハンドル
  ドラッグ     カメラ回転（カメラは自動で車を追う）
  Esc          終了

ルール：60秒でコイン（金の箱）を何個集められるか。壁と障害物には当たる。
スコアはウィンドウのタイトルバーに表示される。
"""

import math
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.engine import Engine, load_model, aabb_hit  # noqa: E402

MODELS = os.path.join(ROOT, "assets", "models")
TEXTURE_DIR = os.path.join(ROOT, "assets", "textures")

# ============================================================
# ★数値で遊べる場所（車の味付け）
# ============================================================
ACCEL = 14.0        # アクセルの強さ
BRAKE = 20.0        # ブレーキの強さ
MAX_SPEED = 16.0    # 最高速
FRICTION = 0.6      # 何もしない時の減速（転がり抵抗っぽさ）
STEER = 110.0       # ハンドルの切れ角（度/秒、速度で効きが変わる）
TIME_LIMIT = 60     # 制限時間（秒）
COIN_COUNT = 5      # コインの数


def random_coin_pos():
    """コース内（壁の内側）にコインの位置をランダムに決める。"""
    return [random.uniform(-17, 17), 0.6, random.uniform(-17, 17)]


def main():
    eng = Engine("コイン集めドライブ", texture_dir=TEXTURE_DIR)
    pygame = eng.pygame
    clock = pygame.time.Clock()

    # --- 世界の配置 ---
    course_boxes = load_model(os.path.join(MODELS, "course.json"))
    eng.spawn(course_boxes)  # コースは動かない物として1回置くだけ

    car = eng.spawn(load_model(os.path.join(MODELS, "car.json")),
                    pos=[0, 0, 12])

    # 壁と障害物（当たり判定用に、コースの箱から「地面以外」を抜き出す）
    obstacles = [b for b in course_boxes if b["size"][1] > 0.2]

    # コイン（金の箱）。1個ずつ物として置く
    coin_boxes = [{"center": [0, 0, 0], "size": [0.7, 0.7, 0.7],
                   "color": [1.0, 0.8, 0.15], "rot": [0, 0, 0]}]
    coins = [eng.spawn(coin_boxes, pos=random_coin_pos())
             for _ in range(COIN_COUNT)]

    # --- 車の状態 ---
    speed = 0.0          # 前進速度（マイナスはバック）
    angle = 0.0          # 車の向き（ラジアン）
    score = 0
    start = time.time()
    finished = False

    while eng.poll():
        dt = min(clock.tick(60) / 1000.0, 0.05)  # 経過時間（秒）
        remain = TIME_LIMIT - (time.time() - start)

        # --- 入力 → 車の動き（ミニ物理） ---
        if eng.key_down("K_w"):
            speed += ACCEL * dt
        if eng.key_down("K_s"):
            if speed > 0.5:
                speed -= BRAKE * dt        # 走っている間はブレーキ
            else:
                speed -= ACCEL * 0.4 * dt  # 止まり気味ならバックに入る
        # 摩擦で少しずつ減速し、最高速で頭打ち
        speed -= speed * FRICTION * dt
        speed = max(-MAX_SPEED * 0.35, min(MAX_SPEED, speed))
        # ハンドルは速度がある時だけ効く（速いほど曲がりにくく）
        steer_input = (1 if eng.key_down("K_a") else 0) - \
                      (1 if eng.key_down("K_d") else 0)
        if abs(speed) > 0.1:
            angle += steer_input * math.radians(STEER) * dt \
                * (1 if speed > 0 else -1) * min(1.0, abs(speed) / 6.0)

        # 向きから前進ベクトルを作って位置を進める
        prev_pos = list(car["pos"])
        car["pos"][0] += math.cos(angle) * speed * dt
        car["pos"][2] += -math.sin(angle) * speed * dt
        car["rot_y"] = math.degrees(angle)

        # --- 当たり判定：壁・障害物 ---
        car_center = [car["pos"][0], 0.6, car["pos"][2]]
        car_size = [2.4, 1.2, 1.2]
        for ob in obstacles:
            if aabb_hit(car_center, car_size, ob["center"], ob["size"]):
                car["pos"] = prev_pos  # 当たったら前の位置に戻す
                speed *= 0.3           # 速度も落とす
                break

        # --- 当たり判定：コイン ---
        spin = (time.time() * 90) % 360  # コインの回転演出
        for coin in coins:
            coin["rot_y"] = spin
            cc = [coin["pos"][0], 0.6, coin["pos"][2]]
            if aabb_hit(car_center, car_size, cc, [0.9, 1.2, 0.9]):
                score += 1
                coin["pos"] = random_coin_pos()  # 集めたら別の場所へ

        # --- カメラは車を追う ---
        eng.cam_target = [car["pos"][0], 0.5, car["pos"][2]]

        # --- スコア表示（タイトルバー） ---
        if remain > 0:
            eng.set_caption(f"コイン集めドライブ — スコア {score} / 残り {remain:.0f} 秒")
        elif not finished:
            finished = True
            eng.set_caption(f"終了！ スコア {score} — そのまま自由に走れます（Escで終了）")
            print(f"最終スコア: {score}")

        eng.draw()

    pygame.quit()


if __name__ == "__main__":
    main()
