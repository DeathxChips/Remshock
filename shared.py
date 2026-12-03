import random
import pygame
from assets import assets

# ---------- Константы ----------
W, H = 960, 540
GRAVITY = 0.9
JUMP = -18
SPEED = 6
GROUND_Y = H - 45

# Пути к PNG-спрайтам
PLAYER_SPRITE_PATH = "player_1.png"
PLAYER_WALK_1_PATH = "GGshka_Rem_walk1.png"
PLAYER_WALK_2_PATH = "GGshka_Rem_walk2.png"
PLAYER_JUMP_PATH = "player_1_j.png"
PLAYER_DASH_PATH = "player_1_d.png"
BOSS_SPRITE_PATH = "boss_1.png"
BOSS_ATTACK_1_PATH = "boss_1_a_1.png"
BOSS_ATTACK_2_PATH = "boss_1_a_2.png"
TILESET_PATH = "tilesetgrass.png"
BULLET_SHEET_PATH = "FoxShotSheet.png"


def get_font(size, bold=False):
    return pygame.font.SysFont("dejavusansmono,consolas,couriernew,arial", size, bold=bold)


def load_sprite(path, size, fallback_color):
    """Совместимость со старым вызовом через единый AssetManager."""
    return assets.get_sprite(path, size, fallback_color)


def load_ground_tile(path, target_h):
    """Совместимость со старым вызовом через единый AssetManager."""
    return assets.get_ground_tile(path, target_h)


def load_player_bullet_sprites(path, scale=2):
    """Загружает спрайты пули игрока вправо и влево через единый AssetManager."""
    right_img = assets.get_subsurface(
        path,
        rect=(36, 51, 5, 12),
        scale=scale,
        rotate=-90,
        flip_x=False,
        flip_y=False,
    )
    if right_img is None:
        return None, None

    left_img = assets.get_subsurface(
        path,
        rect=(36, 51, 5, 12),
        scale=scale,
        rotate=-90,
        flip_x=True,
        flip_y=False,
    )
    return right_img, left_img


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
    def __init__(
        self,
        sprite_path=PLAYER_SPRITE_PATH,
        walk_1_path=PLAYER_WALK_1_PATH,
        walk_2_path=PLAYER_WALK_2_PATH,
        jump_path=PLAYER_JUMP_PATH,
        dash_path=PLAYER_DASH_PATH,
    ):
        self.w, self.h = 56, 68

        # Базовый кадр (стойка)
        idle_left = assets.get_sprite(sprite_path, (self.w, self.h), (70, 170, 255))
        idle_right = pygame.transform.flip(idle_left, True, False)

        # Кадры ходьбы
        walk1_left = assets.get_sprite(walk_1_path, (self.w, self.h), (70, 170, 255))
        walk1_right = pygame.transform.flip(walk1_left, True, False)

        walk2_left = assets.get_sprite(walk_2_path, (self.w, self.h), (70, 170, 255))
        walk2_right = pygame.transform.flip(walk2_left, True, False)

        # Анимация прыжка (j-jump)
        jump_left = assets.get_sprite(jump_path, (self.w, self.h), (90, 195, 255))
        jump_right = pygame.transform.flip(jump_left, True, False)

        # Анимация дэша (d-dash)
        dash_left = assets.get_sprite(dash_path, (self.w, self.h), (140, 235, 255))
        dash_right = pygame.transform.flip(dash_left, True, False)

        self.frames_left = {
            "idle": idle_left,
            "walk": [walk1_left, walk2_left],
            "j-jump": jump_left,
            "d-dash": dash_left,
        }
        self.frames_right = {
            "idle": idle_right,
            "walk": [walk1_right, walk2_right],
            "j-jump": jump_right,
            "d-dash": dash_right,
        }
        self.anim_state = "idle"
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
        self.walk_anim_t = 0
        self.anim_state = "idle"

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

        if jump and self.on_ground:
            self.vy = JUMP
            self.on_ground = False

        if dash and self.dash_cd == 0 and self.dash_time == 0:
            self.dash_time = 12
            self.dash_cd = 45
            self.invuln = max(self.invuln, 14)
            for _ in range(6):
                game.particles.append(Particle(
                    self.x + self.w / 2, self.y + self.h / 2,
                    random.uniform(-4, 4), random.uniform(-4, 0),
                    (160, 224, 255), 30))

        if fire:
            self.shoot(game)

        if self.dash_time == 0:
            self.vy += GRAVITY
            self.vy = min(self.vy, 22)

        prev_y = self.y
        self.x += self.vx
        self.y += self.vy

        max_x = (
            game.run_and_gun_level.level_width - self.w
            if game.state == 'run_and_gun'
            else W - self.w
        )
        self.x = max(0.0, min(max_x, self.x))

        has_ground = (
            game.run_and_gun_level.is_over_ground(self.x, self.x + self.w)
            if game.state == 'run_and_gun'
            else True
        )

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

        if game.state == 'boss':
            b = game.boss
            if self.invuln == 0 and \
               self.x < b.x + b.w and self.x + self.w > b.x and \
               self.y < b.y + b.h and self.y + self.h > b.y:
                self.hit(game)

    def sync_walk_animation(self):
        """Обновляет состояние анимации и шаг ходьбы после проверки пола и платформ."""
        if self.dash_time > 0:
            self.anim_state = "d-dash"
            self.walk_anim_t = 0.0
        elif not self.on_ground:
            self.anim_state = "j-jump"
            self.walk_anim_t = 0.0
        elif abs(self.vx) > 0.8:
            self.anim_state = "walk"
            self.walk_anim_t += max(0.6, abs(self.vx) / SPEED)
        else:
            self.anim_state = "idle"
            self.walk_anim_t = 0.0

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

    def get_current_sprite(self):
        bank = self.frames_right if self.facing > 0 else self.frames_left
        if self.anim_state == "d-dash":
            return bank["d-dash"]
        if self.anim_state == "j-jump":
            return bank["j-jump"]
        if self.anim_state == "walk":
            walk_frames = bank["walk"]
            frame_idx = int(self.walk_anim_t // 7) % len(walk_frames)
            return walk_frames[frame_idx]
        return bank["idle"]

    def get_visual_offset(self):
        """Сдвиг отрисовки спрайта (dx, dy) без изменения физического хитбокса (w, h)."""
        # Если спрайт прыжка прижат к левому краю или чуть шире хитбокса,
        # можно сдвинуть его вправо (например, +2 или +3) и/или вверх/вниз по dy.
        if self.anim_state == "j-jump":
            dx = 2 if self.facing > 0 else -2
            dy = 0
            return dx, dy
        if self.anim_state == "d-dash":
            return 0, 0
        return 0, 0

    def draw(self, surf, offset_x=0):
        if not self.alive:
            return
        if self.invuln > 0 and (self.invuln // 4) % 2 == 0:
            return

        img = self.get_current_sprite()
        vis_dx, vis_dy = self.get_visual_offset()
        draw_x = int(self.x - offset_x + vis_dx)
        draw_y = int(self.y + vis_dy)
        surf.blit(img, (draw_x, draw_y))
