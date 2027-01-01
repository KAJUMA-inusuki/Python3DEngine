# -*- coding: utf-8 -*-
"""テクスチャ見本デモ（texture_demo.py）

テクスチャを貼ったモデルを表示するだけの、見て楽しむデモ。
建物（レンガ）・看板（ネオン風サイン）・木箱・地面（アスファルト）を
assets/models/showcase.json から読み込んで並べ、真ん中に car.json の車を置く。
テクスチャ画像そのものは assets/textures/ の PNG ファイル。

操作：
  ドラッグ     カメラ回転（何もしないとゆっくり自動で回る）
  ホイール     ズーム
  Esc          終了

箱データで "texture": "xxx.png" と書くと、その箱に画像が貼られる。
色（color）はテクスチャに掛け算されるので、白 [1,1,1] が基本。
"""

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.engine import Engine, load_model  # noqa: E402

MODELS = os.path.join(ROOT, "assets", "models")
TEXTURE_DIR = os.path.join(ROOT, "assets", "textures")


def main():
    eng = Engine("テクスチャ見本 — ドラッグで回転 / Escで終了",
                 texture_dir=TEXTURE_DIR)
    pygame = eng.pygame
    clock = pygame.time.Clock()

    # 見本の景色（テクスチャつきモデル）と、主役の車
    eng.spawn(load_model(os.path.join(MODELS, "showcase.json")))
    house = eng.spawn(load_model(os.path.join(MODELS, "model.json")),
                    pos=[0.5, 0, 1.5], rot_y=-25)

    eng.distance = 13  # 最初のカメラ距離

    while eng.poll():
        dt = min(clock.tick(60) / 1000.0, 0.05)
        # 何もしない間はカメラがゆっくり回る（ドラッグ中も少し進むのは仕様）
        eng.yaw += dt * 0
        # 車はその場でゆっくり回転（展示ターンテーブル風）
        house["rot_y"] += dt * 0
        eng.draw()

    pygame.quit()


if __name__ == "__main__":
    main()
