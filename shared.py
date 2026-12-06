import math
import random
import pygame
from assets import assets
from controls import ControlSettings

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
BOSS_2_SPRITE_PATH = "boss_2.png"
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
    """Загружает базовый спрайт пули игрока вправо через единый AssetManager."""
    right_img = assets.get_subsurface(
        path,
        rect=(36, 51, 5, 12),
        scale=scale,
        rotate=-90,
        flip_x=False,
        flip_y=False,
    )
    return right_img, right_img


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
        # Физический хитбокс игрока (коллизии, прыжки, платформы)
        self.w, self.h = 56, 68

        # Отдельный визуальный размер кадра прыжка (j-jump), не меняющий хитбокс
        self.jump_vis_w, self.jump_vis_h = 60, 68

        # Базовый кадр (стойка)
        idle_left = assets.get_sprite(sprite_path, (self.w, self.h), (70, 170, 255))
        idle_right = pygame.transform.flip(idle_left, True, False)

        # Кадры ходьбы
        walk1_left = assets.get_sprite(walk_1_path, (self.w, self.h), (70, 170, 255))
        walk1_right = pygame.transform.flip(walk1_left, True, False)

        walk2_left = assets.get_sprite(walk_2_path, (self.w, self.h), (70, 170, 255))
        walk2_right = pygame.transform.flip(walk2_left, True, False)

        # Анимация прыжка (j-jump) с собственным визуальным размером
        jump_left = assets.get_sprite(jump_path, (self.jump_vis_w, self.jump_vis_h), (90, 195, 255))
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
        self.aim_x = 1
        self.aim_y = 0
        self.shoot_cd = 0
        self.dash_cd = 0
        self.dash_time = 0
        self.invuln = 0
        self.alive = True
        self.anim_t = 0
        self.walk_anim_t = 0
        self.anim_state = "idle"

    def _is_under_boss(self, boss):
        """Проверяет, находится ли игрок под боссом по горизонтали (с допуском по краям)."""
        if boss is None or getattr(boss, "hp", 0) <= 0:
            return False
        p_cx = self.x + self.w * 0.5
        b_left = getattr(boss, "x", 0.0)
        b_right = b_left + getattr(boss, "w", 0.0)
        b_top = getattr(boss, "y", 0.0)
        # Игрок под боссом по горизонтали и ниже верхней границы корпуса босса
        over_x = (b_left - 28.0) <= p_cx <= (b_right + 28.0)
        below_top = (self.y + self.h * 0.5) >= b_top
        return over_x and below_top

    def _resolve_fire_direction(self, keys, controls, game=None):
        """Определяет направление выстрела при нажатой кнопке стрельбы:
        - fire_horiz: горизонтальный выстрел (±1.0, 0.0)
        - fire_up_diag: кнопка диагональной стрельбы:
          * если игрок под боссом — стреляет строго по вертикали вверх (0.0, -1.0)
          * если босс не над игроком — стреляет по диагонали вверх (±1.0, -1.0)
        """
        fire_horiz = controls.is_pressed(keys, "fire_horiz")
        fire_up_diag = controls.is_pressed(keys, "fire_up_diag")

        if not (fire_horiz or fire_up_diag):
            return None

        left = controls.is_pressed(keys, "move_left")
        right = controls.is_pressed(keys, "move_right")
        horiz_dir = 0
        if left and not right:
            horiz_dir = -1
        elif right and not left:
            horiz_dir = 1

        if fire_up_diag:
            boss = getattr(game, "boss", None) if game is not None else None
            in_boss_fight = getattr(game, "state", None) in ("boss", "boss_2")
            if in_boss_fight and boss is not None and getattr(boss, "hp", 0) > 0:
                if self._is_under_boss(boss):
                    return 0.0, -1.0
                b_cx = getattr(boss, "x", 0.0) + getattr(boss, "w", 0.0) * 0.5
                p_cx = self.x + self.w * 0.5
                diag_dir = float(horiz_dir) if horiz_dir != 0 else (1.0 if b_cx >= p_cx else -1.0)
                return diag_dir, -1.0

            diag_dir = float(horiz_dir if horiz_dir != 0 else self.facing)
            return diag_dir, -1.0

        return float(horiz_dir if horiz_dir != 0 else self.facing), 0.0

    def update(self, keys, game):
        if not self.alive:
            return
        self.anim_t += 1
        self.shoot_cd = max(0, self.shoot_cd - 1)
        self.dash_cd = max(0, self.dash_cd - 1)
        self.invuln = max(0, self.invuln - 1)

        controls = getattr(game, "controls", None)
        if controls is None:
            controls = ControlSettings()

        left = controls.is_pressed(keys, "move_left")
        right = controls.is_pressed(keys, "move_right")
        jump = controls.is_pressed(keys, "jump")
        dash = controls.is_pressed(keys, "dash")

        if self.dash_time > 0:
            self.dash_time -= 1
            self.vx = self.facing * 14
            self.vy = 0
        else:
            if left and not right:
                self.vx = -SPEED
                self.facing = -1
            elif right and not left:
                self.vx = SPEED
                self.facing = 1
            else:
                self.vx *= 0.7

        fire_dir = self._resolve_fire_direction(keys, controls, game)
        if fire_dir is not None:
            self.aim_x, self.aim_y = fire_dir
            self.shoot(game, self.aim_x, self.aim_y)

        if jump and self.on_ground:
            self.vy = JUMP
            self.on_ground = False

        shift_mod_down = bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)
        if not dash and controls.get("dash") in (pygame.K_LSHIFT, pygame.K_RSHIFT) and shift_mod_down:
            dash = True

        if dash and self.dash_cd == 0 and self.dash_time == 0:
            self.dash_time = 12
            self.dash_cd = 45
            self.invuln = max(self.invuln, 14)
            for _ in range(6):
                game.particles.append(Particle(
                    self.x + self.w / 2, self.y + self.h / 2,
                    random.uniform(-4, 4), random.uniform(-4, 0),
                    (160, 224, 255), 30))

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

        if game.state in ('boss', 'boss_2'):
            b = game.boss
            if b.hp > 0 and self.invuln == 0 and                self.x < b.x + b.w and self.x + self.w > b.x and                self.y < b.y + b.h and self.y + self.h > b.y:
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

    def shoot(self, game, aim_x=None, aim_y=None):
        if self.shoot_cd > 0:
            return
        self.shoot_cd = 8
        speed = 14.0
        raw_x = float(self.facing) if aim_x is None else float(aim_x)
        raw_y = 0.0 if aim_y is None else float(aim_y)
        length = math.hypot(raw_x, raw_y)
        if length <= 1e-6:
            dir_x, dir_y = float(self.facing), 0.0
        else:
            dir_x, dir_y = raw_x / length, raw_y / length

        spawn_x = self.x + self.w / 2.0 + dir_x * 24.0
        spawn_y = self.y + self.h / 2.0 - 4.0 + dir_y * 24.0
        game.bullets.append(Bullet(
            spawn_x,
            spawn_y,
            dir_x * speed,
            dir_y * speed,
            7,
        ))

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
            if game.state in ('boss', 'boss_2', 'run_and_gun'):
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
        """Дополнительный сдвиг отрисовки спрайта (dx, dy) без изменения хитбокса (w, h)."""
        if self.anim_state == "j-jump":
            center_dx = (self.w - self.jump_vis_w) / 2.0
            fine_dx = 1.0 if self.facing > 0 else -1.0
            dy = 0.0
            return center_dx + fine_dx, dy
        if self.anim_state == "d-dash":
            return 0.0, 0.0
        return 0.0, 0.0

    def draw(self, surf, offset_x=0):
        if not self.alive:
            return
        if self.invuln > 0 and (self.invuln // 4) % 2 == 0:
            return

        img = self.get_current_sprite()
        vis_dx, vis_dy = self.get_visual_offset()
        draw_x = int(round(self.x - offset_x + vis_dx))
        draw_y = int(round(self.y + vis_dy))
        surf.blit(img, (draw_x, draw_y))
