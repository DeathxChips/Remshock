import os
import random
import pygame

# ---------- Константы ----------
W, H = 960, 540
GRAVITY = 0.9
JUMP = -18
SPEED = 6
GROUND_Y = H - 45

# Пути к PNG-спрайтам
PLAYER_SPRITE_PATH = "player_1.png"
BOSS_SPRITE_PATH = "boss_1.png"
TILESET_PATH = "tilesetgrass.png"
BULLET_SHEET_PATH = "FoxShotSheet.png"


def get_font(size, bold=False):
    return pygame.font.SysFont("dejavusansmono,consolas,couriernew,arial", size, bold=bold)


def load_sprite(path, size, fallback_color):
    """Загружает PNG с альфа-каналом и подгоняет размер; при ошибке возвращает заглушку."""
    w, h = size
    if path and os.path.isfile(path):
        try:
            img = pygame.image.load(path).convert_alpha()
            return pygame.transform.scale(img, (w, h))
        except pygame.error:
            pass

    fallback = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(fallback, (*fallback_color, 170), (0, 0, w, h), border_radius=8)
    pygame.draw.rect(fallback, (0, 0, 0, 220), (0, 0, w, h), 3, border_radius=8)
    return fallback


def load_ground_tile(path, target_h):
    """Вырезает горизонтальную полосу земли с травой из тайлсета и масштабирует без размытия."""
    if path and os.path.isfile(path):
        try:
            sheet = pygame.image.load(path).convert_alpha()
            sw, sh = sheet.get_size()
            strip_w = max(16, int(sw * 0.25))
            strip_h = max(16, int(sh * 0.22))
            strip_x = 6
            strip_y = max(0, sh - strip_h)

            tile = sheet.subsurface((strip_x, strip_y, strip_w, strip_h)).copy()
            scale_factor = max(1, round(target_h / max(1, tile.get_height())))
            scaled_w = tile.get_width() * scale_factor
            scaled_h = tile.get_height() * scale_factor
            return pygame.transform.scale(tile, (scaled_w, scaled_h))
        except pygame.error:
            pass

    fallback = pygame.Surface((64, target_h), pygame.SRCALPHA)
    fallback.fill((90, 58, 32))
    pygame.draw.rect(fallback, (46, 204, 113), (0, 0, 64, max(8, target_h // 4)))
    return fallback


def load_player_bullet_sprites(path, scale=2):
    """Загружает синий огонёк из спрайт-листа."""
    if path and os.path.isfile(path):
        try:
            sheet = pygame.image.load(path).convert_alpha()
            rect = pygame.Rect(36, 51, 5, 12)
            raw = sheet.subsurface(rect).copy()

            right_img = pygame.transform.rotate(raw, -90)
            right_img = pygame.transform.scale_by(right_img, scale)
            left_img = pygame.transform.flip(right_img, True, False)
            return right_img, left_img
        except (pygame.error, ValueError):
            pass

    return None, None


# ============================================================
# СНАРЯДЫ И ЧАСТИЦЫ
# ============================================================
class Bullet:
    def __init__(self, x, y, vx, vy, r, gravity=0, life=180):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.r = r
        self.gravity = gravity
        self.life = life


class Particle:
    def __init__(self, x, y, vx, vy, color, life):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.color = color
        self.life = life
        self.max_life = life


# ============================================================
# ИГРОК
# ============================================================
class Player:
    def __init__(self, sprite_path=PLAYER_SPRITE_PATH):
        self.w, self.h = 56, 68
        self.sprite_left = load_sprite(sprite_path, (self.w, self.h), (70, 170, 255))
        self.sprite_right = pygame.transform.flip(self.sprite_left, True, False)
        self.reset()

    def reset(self):
        self.x = 200.0
        self.y = float(GROUND_Y - self.h)
        self.vx = self.vy = 0.0
        self.on_ground = True
        self.hp, self.max_hp = 3, 3
        self.facing = 1
        self.shoot_cd = 0
        self.dash_cd = 0
        self.dash_time = 0
        self.invuln = 0
        self.alive = True
        self.anim_t = 0

    def update(self, keys, game):
        if not self.alive:
            return
        self.anim_t += 1
        self.shoot_cd = max(0, self.shoot_cd - 1)
        self.dash_cd = max(0, self.dash_cd - 1)
        self.invuln = max(0, self.invuln - 1)

        left = keys[pygame.K_LEFT] or keys[pygame.K_a]
        right = keys[pygame.K_RIGHT] or keys[pygame.K_d]
        jump = keys[pygame.K_SPACE] or keys[pygame.K_w] or keys[pygame.K_UP]
        fire = keys[pygame.K_x] or keys[pygame.K_j]
        dash = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT] or keys[pygame.K_k]

        # Рывок
        if self.dash_time > 0:
            self.dash_time -= 1
            self.vx = self.facing * 14
            self.vy = 0
        else:
            if left:
                self.vx = -SPEED
                self.facing = -1
            elif right:
                self.vx = SPEED
                self.facing = 1
            else:
                self.vx *= 0.7

        # Прыжок
        if jump and self.on_ground:
            self.vy = JUMP
            self.on_ground = False

        # Старт рывка
        if dash and self.dash_cd == 0 and self.dash_time == 0:
            self.dash_time = 12
            self.dash_cd = 45
            self.invuln = max(self.invuln, 14)
            for _ in range(6):
                game.particles.append(Particle(
                    self.x + self.w / 2, self.y + self.h / 2,
                    random.uniform(-4, 4), random.uniform(-4, 0),
                    (160, 224, 255), 30))

        # Стрельба
        if fire:
            self.shoot(game)

        # Гравитация
        if self.dash_time == 0:
            self.vy += GRAVITY
            self.vy = min(self.vy, 22)

        prev_y = self.y
        self.x += self.vx
        self.y += self.vy

        # Границы уровня
        max_x = (
            game.run_and_gun_level.level_width - self.w
            if game.state == 'run_and_gun'
            else W - self.w
        )
        self.x = max(0.0, min(max_x, self.x))

        # Коллизия с землёй только там, где есть твёрдый пол (не над пропастью!)
        has_ground = (
            game.run_and_gun_level.is_over_ground(self.x, self.x + self.w)
            if game.state == 'run_and_gun'
            else True
        )

        # Приземляемся на землю, только если пришли сверху (не сбоку из пропасти)
        if (
            has_ground
            and self.vy >= 0
            and prev_y + self.h <= GROUND_Y + 14
            and self.y + self.h >= GROUND_Y
        ):
            self.y = float(GROUND_Y - self.h)
            self.vy = 0.0
            self.on_ground = True
        else:
            self.on_ground = False

        # Контакт с боссом только в режиме босса
        if game.state == 'boss':
            b = game.boss
            if self.invuln == 0 and \
               self.x < b.x + b.w and self.x + self.w > b.x and \
               self.y < b.y + b.h and self.y + self.h > b.y:
                self.hit(game)

    def shoot(self, game):
        if self.shoot_cd > 0:
            return
        self.shoot_cd = 8
        game.bullets.append(Bullet(
            self.x + self.w / 2 + self.facing * 25,
            self.y + self.h / 2 - 5,
            self.facing * 14, 0, 7))

    def hit(self, game):
        self.hp -= 1
        self.invuln = 60
        game.screen_shake = 12
        for _ in range(12):
            game.particles.append(Particle(
                self.x + self.w / 2, self.y + self.h / 2,
                random.uniform(-4, 4), random.uniform(-6, 2),
                (255, 64, 64), 30))
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            if game.state in ('boss', 'run_and_gun'):
                game.state = 'lose'

    def draw(self, surf, offset_x=0):
        if not self.alive:
            return
        if self.invuln > 0 and (self.invuln // 4) % 2 == 0:
            return

        img = self.sprite_right if self.facing > 0 else self.sprite_left
        surf.blit(img, (int(self.x - offset_x), int(self.y)))
