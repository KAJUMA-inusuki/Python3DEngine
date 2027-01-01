# -*- coding: utf-8 -*-
"""回転ラボ（rotation_lab.py）— 親子回転とサスペンションの実験

エンジン v0.5 で入った2つの仕組みを目で見るための実験場：
  1. 階層（親子）：車体（親）の下にタイヤとステアリング（子）を
     ぶら下げ、親が傾いても子が正しく付いてくる
  2. 親の3軸回転：車体がヨー（Y）だけでなくピッチ（Z）・ロール（X）
     にも傾ける

シーン：
  - A/D でハンドルを切ると、前輪がステアし、ステアリングが
    傾いた軸のまま連動して回る（親子の2段重ねの実演）
  - SPACE を押すと車がゆっくり前進して、右前タイヤだけ段差に
    乗り上げる。4輪の接地高さから車体の傾き（ピッチ＋ロール）と
    各輪のストロークを計算する「簡易サスペンション」付き

操作：
  A / D        ハンドル
  SPACE        段差に乗り上げる / 降りる
  ドラッグ     カメラ回転 / ホイール：ズーム
  Esc          終了
"""

import math
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.engine import Engine, load_model  # noqa: E402

MODELS = os.path.join(ROOT, "assets", "models")
TEXTURE_DIR = os.path.join(ROOT, "assets", "textures")

# ============================================================
# ★数値で遊べる場所
# ============================================================
STEP_H = 0.35        # 段差の高さ（m）
STEER_MAX = 32.0     # ハンドルの最大切れ角（度）
STEER_RATIO = 9.0    # ステアリングのギヤ比（切れ角1°で何度回るか）
CREEP_SPEED = 0.45   # 段差へ近づく／離れる速さ（m/秒）

# 車の寸法（car.json の実寸から）
WHEEL_R = 0.28                       # タイヤ半径
WHEELBASE = 1.64                     # 前後タイヤ中心の距離（x: ±0.82）
TRACK = 1.04                         # 左右タイヤ中心の距離（z: ±0.52）
WHEEL_POS = {                        # タイヤ中心の位置（車体から見た座標）
    "FL": (0.82, -0.52), "FR": (0.82, 0.52),
    "RL": (-0.82, -0.52), "RR": (-0.82, 0.52),
}
CAR_ON_X = 0.75      # 段差に乗り上げた時の車の x 位置
CAR_OFF_X = 0.0      # 降りている時の車の x 位置

# 段差の置き場所（右前タイヤの進路の上）
STEP_X0, STEP_X1 = 1.15, 2.15
STEP_Z0, STEP_Z1 = 0.17, 0.87


# ============================================================
# 地面の高さ（今は段差だけ。将来はコース全体に広げられる）
# ============================================================
def ground_at(x, z):
    """座標 (x, z) の地面の高さを返す。

    段差の縁はタイヤ半径ぶんの「なだらかな坂」として近似する
    （タイヤが縁を転がり上がる様子を再現するため）。
    """
    if not (STEP_Z0 <= z <= STEP_Z1):
        return 0.0
    ramp = 2 * WHEEL_R
    t_in = max(0.0, min(1.0, (x - (STEP_X0 - WHEEL_R)) / ramp))
    t_out = max(0.0, min(1.0, ((STEP_X1 + WHEEL_R) - x) / ramp))
    return STEP_H * min(t_in, t_out)


# ============================================================
# 簡易サスペンション：4輪の接地高さ → 車体の姿勢と各輪ストローク
# ============================================================
def compute_pose(grounds):
    """grounds = {"FL": 高さ, ...} から以下を計算して返す：
      body_y    … 車体の高さ（4輪の平均）
      pitch     … 前後の傾き（度、rot の z 成分。前が上がると＋）
      roll      … 左右の傾き（度、rot の x 成分。右が上がると−）
      local_y   … 各タイヤの、車体から見た中心の高さ（ストローク込み）

    考え方：車体は4輪の平均的な高さ・傾きに収まり、各タイヤは
    残りの差ぶんだけストローク（縮み／伸び）して地面に付く。
    ※小さい角度の近似計算（傾きが大きいと少しずれる）
    """
    front = (grounds["FL"] + grounds["FR"]) / 2
    rear = (grounds["RL"] + grounds["RR"]) / 2
    left = (grounds["FL"] + grounds["RL"]) / 2
    right = (grounds["FR"] + grounds["RR"]) / 2
    body_y = (front + rear) / 2
    pitch = math.degrees(math.atan2(front - rear, WHEELBASE))
    roll = -math.degrees(math.atan2(right - left, TRACK))
    th, ph = math.radians(pitch), math.radians(roll)
    local_y = {}
    for name, (lx, lz) in WHEEL_POS.items():
        # タイヤ中心の世界での高さ（地面＋半径）から逆算する
        y = (grounds[name] + WHEEL_R) - body_y - lx * th + lz * ph
        local_y[name] = max(WHEEL_R - 0.25, min(WHEEL_R + 0.25, y))
    return body_y, pitch, roll, local_y


# ============================================================
# 部品の箱データ
# ============================================================
def wheel_boxes():
    """タイヤ1本分（中心が原点）。十字スポークで回転が見えるように。"""
    tire = [0.05, 0.05, 0.05]
    spoke = [0.75, 0.75, 0.78]
    return [
        {"center": [0, 0, 0], "size": [0.56, 0.56, 0.24], "color": tire},
        {"center": [0, 0, 0], "size": [0.58, 0.13, 0.25], "color": spoke},
        {"center": [0, 0, 0], "size": [0.13, 0.58, 0.25], "color": spoke},
    ]


def steering_boxes():
    """ステアリングホイール（中心が原点、リムは YZ 平面内）。

    回転軸は x 方向。呼び出し側で rot=[回転, 0, 傾き] とすると、
    エンジンの回転順（X→Y→Z）で「自分の軸で回ってから傾く」になる。
    """
    rim = [0.16, 0.16, 0.18]
    return [
        {"center": [0, 0.21, 0], "size": [0.05, 0.06, 0.48], "color": rim},
        {"center": [0, -0.21, 0], "size": [0.05, 0.06, 0.48], "color": rim},
        {"center": [0, 0, 0.21], "size": [0.05, 0.48, 0.06], "color": rim},
        {"center": [0, 0, -0.21], "size": [0.05, 0.48, 0.06], "color": rim},
        {"center": [0, 0, 0], "size": [0.05, 0.07, 0.44], "color": rim},
        {"center": [0, -0.1, 0], "size": [0.05, 0.24, 0.07], "color": rim},
        {"center": [0, 0, 0], "size": [0.10, 0.12, 0.12],
         "color": [0.30, 0.30, 0.33]},
    ]


def main():
    eng = Engine("回転ラボ", texture_dir=TEXTURE_DIR)
    pygame = eng.pygame
    clock = pygame.time.Clock()
    eng.distance = 7.5

    # --- 地面と段差（動かない物） ---
    eng.spawn([
        {"center": [1.0, -0.06, 0], "size": [26, 0.12, 18],
         "color": [0.16, 0.17, 0.19]},
        {"center": [(STEP_X0 + STEP_X1) / 2, STEP_H / 2,
                    (STEP_Z0 + STEP_Z1) / 2],
         "size": [STEP_X1 - STEP_X0, STEP_H, STEP_Z1 - STEP_Z0],
         "color": [0.45, 0.46, 0.48]},
    ])

    # --- 車体（親）：car.json からタイヤ箱を除いたもの ---
    car_boxes = load_model(os.path.join(MODELS, "car.json"))
    body_boxes = [b for b in car_boxes if b["size"] != [0.56, 0.56, 0.24]]
    body = eng.spawn(body_boxes, pos=[CAR_OFF_X, 0, 0], rot=[0, 0, 0])

    # --- タイヤ（子）：前輪は「ステア用グループ → 回転用」の2段重ね ---
    wheels = {}
    for name, (lx, lz) in WHEEL_POS.items():
        if name.startswith("F"):
            steer = eng.spawn([], pos=[lx, WHEEL_R, lz], rot=[0, 0, 0],
                              parent=body)
            spin = eng.spawn(wheel_boxes(), pos=[0, 0, 0], rot=[0, 0, 0],
                             parent=steer)
            wheels[name] = (steer, spin)
        else:
            spin = eng.spawn(wheel_boxes(), pos=[lx, WHEEL_R, lz],
                             rot=[0, 0, 0], parent=body)
            wheels[name] = (None, spin)

    # --- ステアリング（子）：右ハンドル位置、軸を20°傾けてある ---
    steering = eng.spawn(steering_boxes(), pos=[0.30, 0.95, 0.28],
                         rot=[0, 0, 20], parent=body)

    # --- 状態 ---
    steer = 0.0        # ハンドル切れ角（度）
    spin = 0.0         # タイヤの転がり回転（度）
    car_x = CAR_OFF_X  # 車の x 位置
    on_step = False    # 段差に乗り上げ中か
    prev_space = False

    while eng.poll():
        dt = min(clock.tick(60) / 1000.0, 0.05)

        # ハンドル（A/D）：押している間だけ切れ角が動く
        if eng.key_down("K_a"):
            steer = min(STEER_MAX, steer + 90 * dt)
        elif eng.key_down("K_d"):
            steer = max(-STEER_MAX, steer - 90 * dt)
        elif not on_step:
            steer *= max(0.0, 1 - 6 * dt)  # 平地では自然に真っ直ぐへ戻る

        # SPACE で段差の乗り上げ／降りを切り替え（押した瞬間だけ反応）
        space = eng.key_down("K_SPACE")
        if space and not prev_space:
            on_step = not on_step
        prev_space = space

        # 車をゆっくり前進／後退させ、進んだ分だけタイヤを転がす
        target_x = CAR_ON_X if on_step else CAR_OFF_X
        move = max(-CREEP_SPEED * dt, min(CREEP_SPEED * dt, target_x - car_x))
        car_x += move
        spin -= math.degrees(move / WHEEL_R)

        # 4輪それぞれの接地高さを測り、車体の姿勢とストロークを決める
        grounds = {name: ground_at(car_x + lx, lz)
                   for name, (lx, lz) in WHEEL_POS.items()}
        body_y, pitch, roll, local_y = compute_pose(grounds)
        body["pos"] = [car_x, body_y, 0]
        body["rot"] = [roll, 0, pitch]

        # 子たちへ反映：ステア・転がり・ストローク・ステアリング連動
        for name, (steer_obj, spin_obj) in wheels.items():
            if steer_obj is not None:
                steer_obj["rot"] = [0, steer, 0]
                steer_obj["pos"][1] = local_y[name]
            else:
                spin_obj["pos"][1] = local_y[name]
            spin_obj["rot"] = [0, 0, spin]
        steering["rot"] = [-steer * STEER_RATIO, 0, 20]

        eng.cam_target = [car_x + 0.3, 0.5, 0]
        eng.set_caption(
            f"回転ラボ — ハンドル {steer:.0f}° / ピッチ {pitch:.1f}° / "
            f"ロール {roll:.1f}° / 段差 {'ON' if on_step else 'OFF'}"
            "（SPACEで切替）")
        eng.draw()

    pygame.quit()


if __name__ == "__main__":
    main()
