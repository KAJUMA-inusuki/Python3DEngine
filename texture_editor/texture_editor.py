# -*- coding: utf-8 -*-
"""テクスチャ作成ツール（texture_editor.py）— ドット絵エディタ

16×16 のドット絵を描いて、PNGで保存する小さなツール。
保存したPNGは、モデルの箱データで "texture": "ファイル名" と書けば
そのままエンジン側で貼れる。

操作：
  左クリック / ドラッグ   描く
  右クリック / ドラッグ   消す（透明に戻す）
  下のパレットをクリック  色を選ぶ（数字キー 1〜9,0 でも選択可）
  S                       assets/textures/texture.png に保存
  C                       全消し
  Esc                     終了

このツールは pygame だけで動く（GPU描画は使わない）。
"""

import os

import pygame

# ============================================================
# ★数値で遊べる場所
# ============================================================
GRID = 16        # ドットの数（16×16）
CELL = 26        # 1ドットの表示サイズ（ピクセル）
PALETTE = [
    (0, 0, 0), (255, 255, 255), (200, 40, 30), (240, 130, 20),
    (250, 210, 60), (60, 170, 70), (50, 110, 200), (140, 90, 200),
    (240, 140, 180), (120, 80, 50), (110, 110, 120), (45, 48, 55),
]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_PATH = os.path.join(ROOT, "assets", "textures", "texture.png")

PALETTE_H = 40   # 下部のパレット帯の高さ
W = GRID * CELL
H = GRID * CELL + PALETTE_H


def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("テクスチャ作成 — S:保存 / C:全消し")

    # 描画先は GRID×GRID の小さな Surface（透明つき）。表示時に拡大する
    canvas = pygame.Surface((GRID, GRID), pygame.SRCALPHA)
    canvas.fill((0, 0, 0, 0))
    current = 3  # 選択中の色番号

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_s:
                    os.makedirs(os.path.dirname(SAVE_PATH), exist_ok=True)
                    pygame.image.save(canvas, SAVE_PATH)
                    print(f"保存しました: {SAVE_PATH}")
                elif event.key == pygame.K_c:
                    canvas.fill((0, 0, 0, 0))
                elif pygame.K_1 <= event.key <= pygame.K_9:
                    current = min(event.key - pygame.K_1, len(PALETTE) - 1)
                elif event.key == pygame.K_0:
                    current = min(9, len(PALETTE) - 1)
            elif event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
                mx, my = pygame.mouse.get_pos()
                if event.type == pygame.MOUSEBUTTONDOWN and my >= GRID * CELL:
                    # パレット帯のクリックで色選択
                    idx = mx // CELL
                    if idx < len(PALETTE):
                        current = idx
                    continue
                # ドラッグ中（ボタン押下中）だけ描く
                buttons = pygame.mouse.get_pressed() if event.type == pygame.MOUSEMOTION \
                    else (event.button == 1, False, event.button == 3)
                gx, gy = mx // CELL, my // CELL
                if 0 <= gx < GRID and 0 <= gy < GRID:
                    if buttons[0]:
                        canvas.set_at((gx, gy), PALETTE[current] + (255,))
                    elif buttons[2]:
                        canvas.set_at((gx, gy), (0, 0, 0, 0))

        # --- 表示 ---
        screen.fill((60, 60, 70))
        # 透明部分が分かるよう市松模様を敷く
        for gy in range(GRID):
            for gx in range(GRID):
                base = (150, 150, 150) if (gx + gy) % 2 == 0 else (110, 110, 110)
                pygame.draw.rect(screen, base, (gx * CELL, gy * CELL, CELL, CELL))
        screen.blit(pygame.transform.scale(canvas, (W, GRID * CELL)), (0, 0))
        # グリッド線
        for i in range(GRID + 1):
            pygame.draw.line(screen, (40, 40, 45), (i * CELL, 0), (i * CELL, GRID * CELL))
            pygame.draw.line(screen, (40, 40, 45), (0, i * CELL), (W, i * CELL))
        # パレット帯
        for i, col in enumerate(PALETTE):
            rect = (i * CELL, GRID * CELL, CELL, PALETTE_H)
            pygame.draw.rect(screen, col, rect)
            if i == current:
                pygame.draw.rect(screen, (255, 255, 0), rect, 3)
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
