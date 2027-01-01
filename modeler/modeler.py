# -*- coding: utf-8 -*-
"""モデリングツール v1.2（modeler.py）— Python3Dエンジンプロジェクト

箱を置いて、移動・拡大縮小・回転・せん断で形を作るツール。
描画まわりは engine に任せている。

v1.1 の変更点（和真の改善案）：
  - キーは「押した瞬間に1回 → 0.2秒押し続けると連続」と、テキストカーソル
    と同じ効き方にした（ちょい動かしと一気に動かしの両対応）
  - 選択中の箱は、白い枠線で囲って示す（色はそのまま見える）
  - せん断に「縦方向」を追加（横にいくほど上にずれる）

v1.2 の変更点：
  - O キーで「対象ファイル」を assets/models 内の JSON から切り替え
    られるようにした（Shift+O で逆順）。S / L は対象ファイルへ
    保存 / 読込する。対象はタイトルバーに表示される

操作：
  ドラッグ        視点回転 / ホイール：ズーム
  B               箱を追加
  Tab             次の箱を選択
  矢印キー        選択中の箱を X/Z 移動
  PgUp / PgDn     選択中の箱を 上/下 移動
  Shift+矢印      選択中の箱のサイズ変更（X/Z）
  Shift+PgUp/Dn   選択中の箱のサイズ変更（Y）
  Q / E           Y回転（-/+ 15度）
  Z / X           せん断・横（上にいくほど x へ、-/+ 0.1）
  A / D           せん断・奥行（上にいくほど z へ、-/+ 0.1）
  R / F           せん断・縦（横にいくほど y へ、+/ー 0.1）
  C               色を次へ
  Backspace       選択中の箱を削除
  O               対象ファイルを次へ（Shift+O で前へ）
  S / L           対象ファイルへ保存 / から読込
  Esc             終了
"""

import os
import sys
import time

# プロジェクトのルートを import の探索先に加える（engine を使うため）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine.engine import Engine, load_model, save_model  # noqa: E402

MODELS_DIR = os.path.join(ROOT, "assets", "models")
TEXTURE_DIR = os.path.join(ROOT, "assets", "textures")


def list_model_files():
    """assets/models にある JSON ファイル名の一覧（名前順）。"""
    if not os.path.isdir(MODELS_DIR):
        return []
    return sorted(f for f in os.listdir(MODELS_DIR) if f.endswith(".json"))

# 箱の色パレット（Cキーで順に切り替わる）
PALETTE = [
    [1.00, 0.55, 0.10],  # ナトリウムオレンジ
    [0.85, 0.30, 0.25],
    [0.35, 0.55, 0.85],
    [0.45, 0.80, 0.45],
    [0.85, 0.80, 0.40],
    [0.65, 0.50, 0.85],
    [0.90, 0.90, 0.90],
    [0.15, 0.15, 0.18],
]

MOVE = 0.25   # 1ステップで動く量
SIZE = 0.25   # 1ステップで変わるサイズ
REPEAT_DELAY = 0.2     # 長押し開始までの待ち時間（秒）★遊べる数値
REPEAT_INTERVAL = 0.05  # 長押し中の繰り返し間隔（秒）★遊べる数値


class KeyRepeat:
    """テキストカーソル式のキーリピート。

    押した瞬間に1回発火し、REPEAT_DELAY 秒押し続けたら
    REPEAT_INTERVAL 秒ごとに発火し続ける。
    """

    def __init__(self):
        self._state = {}  # キー -> [押した時刻, 最後に発火した時刻]

    def fired(self, key, is_down, now):
        if not is_down:
            self._state.pop(key, None)
            return False
        st = self._state.get(key)
        if st is None:  # 押した瞬間
            self._state[key] = [now, now]
            return True
        if now - st[0] >= REPEAT_DELAY and now - st[1] >= REPEAT_INTERVAL:
            st[1] = now
            return True
        return False


def new_box(n):
    return {"center": [(n % 5) - 2, 0.5, (n % 3) - 1],
            "size": [1, 1, 1], "color": list(PALETTE[n % len(PALETTE)]),
            "rot": [0, 0, 0], "shear": [0, 0, 0]}


def main():
    eng = Engine("モデラー v1.2 — B:追加 / Tab:選択 / O:ファイル切替",
                 texture_dir=TEXTURE_DIR)
    pygame = eng.pygame
    clock = pygame.time.Clock()
    repeater = KeyRepeat()

    # 対象ファイル（S / L の相手）。O キーで切り替える
    target = "model.json"

    def target_path():
        return os.path.join(MODELS_DIR, target)

    # 床（保存されない目安用の大きな薄い箱）
    floor = [{"center": [0, -0.05, 0], "size": [30, 0.1, 30],
              "color": [0.13, 0.15, 0.20]}]

    boxes = [new_box(0)]
    boxes[0]["center"] = [0, 0.5, 0]
    selected = 0

    prev = {}  # 1回だけ効かせるキー用の前フレーム状態

    while eng.poll():
        clock.tick(60)
        now = time.time()
        keys = eng.keys
        box = boxes[selected] if boxes else None
        shift = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]

        # --- リピート対応キー（移動・サイズ・回転・せん断） ---
        if box is not None:
            c, s = box["center"], box["size"]
            if repeater.fired("left", keys[pygame.K_LEFT], now):
                if shift:
                    s[0] = max(0.1, s[0] - SIZE)
                else:
                    c[0] -= MOVE
            if repeater.fired("right", keys[pygame.K_RIGHT], now):
                if shift:
                    s[0] += SIZE
                else:
                    c[0] += MOVE
            if repeater.fired("up", keys[pygame.K_UP], now):
                if shift:
                    s[2] = max(0.1, s[2] - SIZE)
                else:
                    c[2] -= MOVE
            if repeater.fired("down", keys[pygame.K_DOWN], now):
                if shift:
                    s[2] += SIZE
                else:
                    c[2] += MOVE
            if repeater.fired("pgup", keys[pygame.K_PAGEUP], now):
                if shift:
                    s[1] += SIZE
                else:
                    c[1] += MOVE
            if repeater.fired("pgdn", keys[pygame.K_PAGEDOWN], now):
                if shift:
                    s[1] = max(0.1, s[1] - SIZE)
                else:
                    c[1] = max(0.05, c[1] - MOVE)
            if repeater.fired("q", keys[pygame.K_q], now):
                box["rot"][1] -= 15
            if repeater.fired("e", keys[pygame.K_e], now):
                box["rot"][1] += 15
            if repeater.fired("z", keys[pygame.K_z], now):
                box["shear"][0] = round(box["shear"][0] - 0.1, 2)
            if repeater.fired("x", keys[pygame.K_x], now):
                box["shear"][0] = round(box["shear"][0] + 0.1, 2)
            if repeater.fired("a", keys[pygame.K_a], now):
                box["shear"][1] = round(box["shear"][1] - 0.1, 2)
            if repeater.fired("d", keys[pygame.K_d], now):
                box["shear"][1] = round(box["shear"][1] + 0.1, 2)
            if repeater.fired("r", keys[pygame.K_r], now):
                box["shear"][2] = round(box["shear"][2] + 0.1, 2)
            if repeater.fired("f", keys[pygame.K_f], now):
                box["shear"][2] = round(box["shear"][2] - 0.1, 2)

        # --- 1回だけ効かせるキー（押した瞬間のみ） ---
        def pressed(name):
            down = bool(keys[getattr(pygame, name)])
            was = prev.get(name, False)
            prev[name] = down
            return down and not was

        if pressed("K_b"):
            boxes.append(new_box(len(boxes)))
            selected = len(boxes) - 1
        if box is not None:
            if pressed("K_TAB") and boxes:
                selected = (selected + 1) % len(boxes)
                box = boxes[selected]
            if pressed("K_c"):
                i = PALETTE.index(box["color"]) if box["color"] in PALETTE else -1
                box["color"] = list(PALETTE[(i + 1) % len(PALETTE)])
            if pressed("K_BACKSPACE") and boxes:
                boxes.pop(selected)
                selected = max(0, min(selected, len(boxes) - 1))
                box = boxes[selected] if boxes else None
            if pressed("K_o"):
                files = list_model_files()
                if files:
                    if target in files:
                        i = files.index(target) + (-1 if shift else 1)
                        target = files[i % len(files)]
                    else:
                        target = files[0]
                    print(f"対象ファイル: {target}（L で読み込みます）")
            if pressed("K_s"):
                save_model(target_path(), boxes)
                print(f"保存しました: {target}（箱 {len(boxes)} 個）")
            if pressed("K_l") and os.path.exists(target_path()):
                boxes = load_model(target_path())
                for b in boxes:  # 旧データにも受け皿を用意（せん断は3要素に揃える）
                    b.setdefault("rot", [0, 0, 0])
                    b["shear"] = (list(b.get("shear", [0, 0])) + [0, 0, 0])[:3]
                selected = 0
                box = boxes[0] if boxes else None
                print(f"読み込みました: {target}（箱 {len(boxes)} 個）")

        # --- 描画 ---
        eng.clear_objects()
        eng.spawn(floor)
        if boxes:
            eng.spawn(boxes)
        # 選択中の箱は、少し大きい箱の白枠で囲う（色はそのまま見える）
        if box is not None:
            ob = dict(box)
            ob["size"] = [v * 1.04 + 0.03 for v in box["size"]]
            eng.outline_box = ob
        else:
            eng.outline_box = None
        eng.set_caption(f"モデラー v1.2 — 対象 {target} / 箱 {len(boxes)} 個"
                        f" / 選択中 {selected + 1 if boxes else 0}"
                        "（O:ファイル切替 L:読込 S:保存）")
        eng.draw()

    pygame.quit()


if __name__ == "__main__":
    main()
