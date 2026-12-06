import math
import random
import pygame

from shared import (
    W,
    H,
    GROUND_Y,
    BOSS_2_SPRITE_PATH,
    load_sprite,
    Particle,
)


class UpwardLoopPlatform:
    """Платформа, зацикленно плывущая вверх от bottom_y к top_y и возвращающаяся вниз."""

    def __init__(self, x, y, w, h, speed_y=-1.4, top_y=130.0, bottom_y=None):
        self.x = float(x)
        self.y = float(y)
        self.prev_y = float(y)
        self.w = int(w)
        self.h = int(h)
        self.speed_y = -abs(float(speed_y))
        self.top_y = float(top_y)
        self.bottom_y = float(GROUND_Y - 24) if bottom_y is None else float(bottom_y)

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.w, self.h)

    @property
    def dy(self):
        return self.y - self.prev_y

    def update(self):
        self.prev_y = self.y
        self.y += self.speed_y
        if self.y < self.top_y:
            # Бесшовный цикл: переносим платформу в нижнюю точку с сохранением остатка шага
            overflow = self.top_y - self.y
            self.y = self.bottom_y - overflow
            self.prev_y = self.y

    def draw(self, surf):
        r = self.rect
        # Плавное появление/исчезновение у краёв цикла
        fade_zone = 28.0
        alpha = 255
        if self.y - self.top_y < fade_zone:
            alpha = max(30, int(255 * max(0.0, (self.y - self.top_y) / fade_zone)))
        elif self.bottom_y - self.y < fade_zone:
            alpha = max(30, int(255 * max(0.0, (self.bottom_y - self.y) / fade_zone)))

        plat_surf = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
        pygame.draw.rect(plat_surf, (58, 46, 78, alpha), (0, 0, r.w, r.h), border_radius=5)
        pygame.draw.rect(plat_surf, (155, 85, 195, alpha), (0, 0, r.w, 5), border_radius=3)
        pygame.draw.rect(plat_surf, (15, 10, 22, alpha), (0, 0, r.w, r.h), 2, border_radius=5)
        surf.blit(plat_surf, (r.x, r.y))


class OrbitBone:
    """Косточка, появляющаяся вокруг игрока при атаке с красными глазами с окном реакции."""

    def __init__(self, center_x, center_y, base_angle, radius=92.0, telegraph_frames=46, strike_frames=28):
        self.cx = float(center_x)
        self.cy = float(center_y)
        self.base_angle = float(base_angle)
        self.angle = float(base_angle)
        self.radius = float(radius)
        self.telegraph_frames = int(telegraph_frames)
        self.strike_frames = int(strike_frames)
        self.step = 0
        self.active_damage = False
        self.done = False
        self.x = self.cx + math.cos(self.angle) * self.radius
        self.y = self.cy + math.sin(self.angle) * self.radius

    def update(self):
        self.step += 1
        if self.step <= self.telegraph_frames:
            # Окно реакции: 4 косточки проявляются вокруг позиции игрока, чтобы можно было увернуться
            t = self.step / max(1, self.telegraph_frames)
            self.angle = self.base_angle + t * 0.45
            cur_r = self.radius * (1.12 - 0.12 * t)
            self.x = self.cx + math.cos(self.angle) * cur_r
            self.y = self.cy + math.sin(self.angle) * cur_r
            self.active_damage = False
        elif self.step <= self.telegraph_frames + self.strike_frames:
            # Фаза удара: косточки резко стягиваются к точке прицела
            u = (self.step - self.telegraph_frames) / max(1, self.strike_frames)
            self.angle = self.base_angle + 0.45 + u * 0.65
            cur_r = self.radius * max(0.05, (1.0 - u) ** 1.35)
            self.x = self.cx + math.cos(self.angle) * cur_r
            self.y = self.cy + math.sin(self.angle) * cur_r
            self.active_damage = u >= 0.25
        else:
            self.done = True
            self.active_damage = False

    def draw(self, surf):
        if self.done:
            return
        is_warning = self.step <= self.telegraph_frames
        if is_warning:
            guide_surf = pygame.Surface((W, H), pygame.SRCALPHA)
            pulse = int(75 + 65 * math.sin(self.step * 0.35))
            pygame.draw.line(
                guide_surf,
                (255, 70, 85, pulse),
                (int(self.x), int(self.y)),
                (int(self.cx), int(self.cy)),
                2,
            )
            surf.blit(guide_surf, (0, 0))

        dx = math.cos(self.angle)
        dy = math.sin(self.angle)
        nx = -dy
        ny = dx
        half_len = 13.0
        p1x, p1y = self.x - dx * half_len, self.y - dy * half_len
        p2x, p2y = self.x + dx * half_len, self.y + dy * half_len

        core_col = (245, 225, 210) if is_warning else (255, 95, 105)
        edge_col = (140, 25, 35) if not is_warning else (45, 20, 28)

        pygame.draw.line(surf, edge_col, (int(p1x), int(p1y)), (int(p2x), int(p2y)), 10)
        pygame.draw.line(surf, core_col, (int(p1x), int(p1y)), (int(p2x), int(p2y)), 6)

        for end_x, end_y in ((p1x, p1y), (p2x, p2y)):
            for side in (-1.0, 1.0):
                kx = end_x + nx * side * 4.5
                ky = end_y + ny * side * 4.5
                pygame.draw.circle(surf, edge_col, (int(kx), int(ky)), 5)
                pygame.draw.circle(surf, core_col, (int(kx), int(ky)), 3)


class VolleyBone:
    """Косточка, появляющаяся над головой босса и летящая медленнее луча."""

    def __init__(self, x, y, vx, vy, radius=13.0, life=240):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)
        self.angle = math.atan2(self.vy, self.vx)
        self.radius = float(radius)
        self.life = int(life)
        self.max_life = int(life)
        self.done = False

    def update(self):
        self.x += self.vx
        self.y += self.vy
        self.angle += 0.14
        self.life -= 1
        if (
            self.life <= 0
            or self.x < -80
            or self.x > W + 80
            or self.y < -80
            or self.y > H + 80
        ):
            self.done = True

    def draw(self, surf):
        if self.done:
            return
        dx = math.cos(self.angle)
        dy = math.sin(self.angle)
        nx = -dy
        ny = dx
        half_len = self.radius
        p1x, p1y = self.x - dx * half_len, self.y - dy * half_len
        p2x, p2y = self.x + dx * half_len, self.y + dy * half_len

        core_col = (242, 232, 218)
        edge_col = (55, 42, 62)

        pygame.draw.line(surf, edge_col, (int(p1x), int(p1y)), (int(p2x), int(p2y)), 10)
        pygame.draw.line(surf, core_col, (int(p1x), int(p1y)), (int(p2x), int(p2y)), 6)

        for end_x, end_y in ((p1x, p1y), (p2x, p2y)):
            for side in (-1.0, 1.0):
                kx = end_x + nx * side * 4.5
                ky = end_y + ny * side * 4.5
                pygame.draw.circle(surf, edge_col, (int(kx), int(ky)), 5)
                pygame.draw.circle(surf, core_col, (int(kx), int(ky)), 3)


class SkullBoss:
    """Летающий босс с 3 фазами, перелётами со сменой стороны, синим бластерным лучом и 4 косточками."""

    def __init__(
        self,
        sprite_path=BOSS_2_SPRITE_PATH,
        red_eyes_path="boss_2_red_eyes.png",
        blue_eyes_path="boss_2_blue_eyes.png",
    ):
        self.w, self.h = 176, 200
        self.right_anchor_x = float(W - self.w - 75)
        self.left_anchor_x = 75.0
        self.base_y = float(GROUND_Y - self.h - 45)
        self.x = self.right_anchor_x
        self.y = self.base_y
        self.max_hp = 120

        base_left = load_sprite(sprite_path, (self.w, self.h), (165, 185, 120))
        red_left = load_sprite(red_eyes_path, (self.w, self.h), (210, 65, 65))
        blue_left = load_sprite(blue_eyes_path, (self.w, self.h), (65, 165, 255))

        self.sprites_by_eyes = {
            'normal': {
                -1: base_left,
                1: pygame.transform.flip(base_left, True, False),
            },
            'red': {
                -1: red_left,
                1: pygame.transform.flip(red_left, True, False),
            },
            'blue': {
                -1: blue_left,
                1: pygame.transform.flip(blue_left, True, False),
            },
        }
        self.sprite = self.sprites_by_eyes['normal'][-1]

        self.platforms = []
        self.bones = []
        self.volley_bones = []
        self.beam_active = False
        self.beam_angle = 0.0
        self.beam_origin = (0.0, 0.0)
        self.beam_length = 0.0
        self.next_attack_type = 'blue_beam'

        self.reset()
        self.mask = pygame.mask.from_surface(self.sprite)

    def create_upward_platforms(self):
        return [
            UpwardLoopPlatform(210, GROUND_Y - 40, 130, 18, speed_y=-1.25, top_y=135.0, bottom_y=float(GROUND_Y - 20)),
            UpwardLoopPlatform(415, GROUND_Y - 140, 130, 18, speed_y=-1.45, top_y=135.0, bottom_y=float(GROUND_Y - 20)),
            UpwardLoopPlatform(620, GROUND_Y - 240, 130, 18, speed_y=-1.65, top_y=135.0, bottom_y=float(GROUND_Y - 20)),
        ]

    def _next_fly_delay(self):
        if self.phase == 1:
            return random.randint(420, 620)
        if self.phase == 2:
            return random.randint(340, 500)
        return random.randint(260, 400)

    def reset(self):
        self.hp = self.max_hp
        self.phase = 1
        self.attack = 'idle'
        self.attack_step = 0
        self.attack_timer = 95
        self.anim_t = 0
        self.hurt = 0
        self.dying = 0
        self.next_attack_type = 'blue_beam'

        self.side = 'right'
        self.facing = -1
        self.sprite = self.sprites_by_eyes['normal'][-1]
        self.x = self.right_anchor_x
        self.y = self.base_y

        self.fly_state = 'hover'
        self.fly_timer = self._next_fly_delay()
        self.target_x = self.right_anchor_x
        self.target_y = self.base_y
        self.anchor_y = self.base_y

        self.bones.clear()
        self.volley_bones.clear()
        self.beam_active = False
        self.beam_length = 0.0
        self.platforms = self.create_upward_platforms()

    def _spawn_four_bones_around_player(self, player):
        px = player.x + player.w * 0.5
        py = player.y + player.h * 0.5
        telegraph = {1: 48, 2: 38, 3: 30}[self.phase]
        strike = 26
        radius = {1: 96.0, 2: 88.0, 3: 82.0}[self.phase]
        self.bones = [
            OrbitBone(px, py, i * (math.pi * 0.5) + 0.35, radius=radius, telegraph_frames=telegraph, strike_frames=strike)
            for i in range(4)
        ]

    def _segment_circle_hit(self, x1, y1, x2, y2, cx, cy, r):
        dx = x2 - x1
        dy = y2 - y1
        len_sq = dx * dx + dy * dy
        if len_sq <= 1e-6:
            return math.hypot(cx - x1, cy - y1) <= r
        t = max(0.0, min(1.0, ((cx - x1) * dx + (cy - y1) * dy) / len_sq))
        proj_x = x1 + t * dx
        proj_y = y1 + t * dy
        return math.hypot(cx - proj_x, cy - proj_y) <= r

    def _update_attacks(self, game):
        p = game.player
        cx = self.x + self.w * 0.5
        cy = self.y + self.h * 0.52

        if self.bones:
            rem_bones = []
            for bone in self.bones:
                bone.update()
                if bone.active_damage and p.alive and p.invuln == 0:
                    px = p.x + p.w * 0.5
                    py = p.y + p.h * 0.5
                    if math.hypot(bone.x - px, bone.y - py) < 22.0:
                        p.hit(game)
                if not bone.done:
                    rem_bones.append(bone)
            self.bones = rem_bones

        if self.volley_bones:
            rem_volley = []
            for vbone in self.volley_bones:
                vbone.update()
                if p.alive and p.invuln == 0:
                    px = p.x + p.w * 0.5
                    py = p.y + p.h * 0.5
                    if math.hypot(vbone.x - px, vbone.y - py) < 21.0:
                        p.hit(game)
                if not vbone.done:
                    rem_volley.append(vbone)
            self.volley_bones = rem_volley

        if self.attack == 'idle':
            self.beam_active = False
            self.beam_length = 0.0
            return

        self.attack_step += 1

        # ---- СИНИЕ ГЛАЗА: СИНИЙ БЛАСТЕРНЫЙ ЛУЧ ----
        # Медленно преследует игрока ТОЛЬКО во время прицеливания (<= aim_end).
        # При инициации луча (> aim_end) угол фиксируется.
        if self.attack == 'blue_beam':
            aim_end = {1: 42, 2: 34, 3: 26}[self.phase]
            fire_start = aim_end
            fire_end = fire_start + {1: 42, 2: 46, 3: 50}[self.phase]

            if self.attack_step <= aim_end:
                self.beam_origin = (cx + self.facing * 24.0 + 5.0, cy + 14.0)
                target_x = p.x + p.w * 0.5
                target_y = p.y + p.h * 0.5
                desired_angle = math.atan2(target_y - self.beam_origin[1], target_x - self.beam_origin[0])
                angle_diff = (desired_angle - self.beam_angle + math.pi) % (2.0 * math.pi) - math.pi

                if self.attack_step == 1:
                    self.beam_angle = desired_angle
                else:
                    aim_turn_speed = {1: 0.01, 2: 0.015, 3: 0.023}[self.phase]
                    step_delta = max(-aim_turn_speed, min(aim_turn_speed, angle_diff))
                    self.beam_angle = (self.beam_angle + step_delta + math.pi) % (2.0 * math.pi) - math.pi

                self.beam_active = False
                self.beam_length = 0.0
            elif fire_start < self.attack_step <= fire_end:
                # Луч инициирован: угол зафиксирован (self.beam_angle больше не меняется)
                self.beam_active = True
                self.beam_length = min(float(W + H) * 1.4, self.beam_length + 95.0)
                ox, oy = self.beam_origin
                ex = ox + math.cos(self.beam_angle) * self.beam_length
                ey = oy + math.sin(self.beam_angle) * self.beam_length
                if p.alive and p.invuln == 0:
                    px = p.x + p.w * 0.5
                    py = p.y + p.h * 0.5
                    if self._segment_circle_hit(ox, oy, ex, ey, px, py, 24.0):
                        p.hit(game)
            else:
                self.beam_active = False
                self.beam_length = 0.0
                self.attack = 'idle'

        # ---- КРАСНЫЕ ГЛАЗА: 4 КОСТОЧКИ ВОКРУГ ИГРОКА ----
        elif self.attack == 'red_bones':
            self.beam_active = False
            if self.attack_step == 14:
                self._spawn_four_bones_around_player(p)
            elif self.attack_step >= 100 and not self.bones:
                self.attack = 'idle'

        # ---- КОСТИ НАД ГОЛОВОЙ: ПОСЛЕДОВАТЕЛЬНЫЙ МЕДЛЕННЫЙ ПОТОК ----
        elif self.attack == 'overhead_bones':
            self.beam_active = False
            total_bones = {1: 5, 2: 6, 3: 7}[self.phase]
            spawn_interval = {1: 15, 2: 12, 3: 10}[self.phase]
            bone_speed = {1: 5, 2: 5, 3: 5}[self.phase]

            # Появляются над головой босса и запускаются одна за другой
            if self.attack_step >= 10 and (self.attack_step - 10) % spawn_interval == 0:
                spawn_idx = (self.attack_step - 10) // spawn_interval
                if spawn_idx < total_bones:
                    spawn_x = self.x + self.w * 0.5 + (spawn_idx - (total_bones - 1) * 0.5) * 14.0
                    spawn_y = self.y - 22.0
                    px = p.x + p.w * 0.5
                    py = p.y + p.h * 0.5
                    ang = math.atan2(py - spawn_y, px - spawn_x)
                    vx = math.cos(ang) * bone_speed
                    vy = math.sin(ang) * bone_speed
                    self.volley_bones.append(VolleyBone(spawn_x, spawn_y, vx, vy, radius=13.0, life=260))

            last_spawn_step = 10 + (total_bones - 1) * spawn_interval
            if self.attack_step > last_spawn_step and not self.volley_bones:
                self.attack = 'idle'

    def update(self, game):
        for plat in self.platforms:
            plat.update()

        if self.hp <= 0:
            self.beam_active = False
            self.bones.clear()
            if self.dying == 0:
                self.dying = 90
                cx, cy = self.x + self.w / 2, self.y + self.h / 2
                for _ in range(40):
                    game.particles.append(Particle(
                        cx, cy,
                        random.uniform(-6, 6), random.uniform(-8, 4),
                        (180, 60, 80), 45))
            self.dying -= 1
            if self.dying <= 0 and game.state == 'boss_2':
                game.state = 'win'
            return

        self.anim_t += 1
        self.hurt = max(0, self.hurt - 1)

        if self.hp < self.max_hp * 0.5 and self.phase == 1:
            self.phase = 2
            game.screen_shake = 20
            for _ in range(25):
                game.particles.append(Particle(
                    self.x + self.w / 2, self.y + self.h / 2,
                    random.uniform(-6, 6), random.uniform(-8, 4),
                    (220, 90, 70), 40))
        if self.hp < self.max_hp * 0.25 and self.phase == 2:
            self.phase = 3
            game.screen_shake = 20
            for _ in range(25):
                game.particles.append(Particle(
                    self.x + self.w / 2, self.y + self.h / 2,
                    random.uniform(-6, 6), random.uniform(-8, 4),
                    (165, 25, 45), 40))

        fly_speed = {1: 8.5, 2: 10.5, 3: 12.5}[self.phase]

        if self.fly_state == 'hover':
            if not hasattr(self, 'anchor_y'):
                self.anchor_y = self.base_y
            anchor_x = self.target_x if hasattr(self, 'target_x') and self.x == self.target_x else (
                self.right_anchor_x if self.side == 'right' else self.left_anchor_x
            )
            hover_x = anchor_x + math.cos(self.anim_t * 0.035) * 16.0
            hover_y = self.anchor_y + math.sin(self.anim_t * 0.055) * 12.0
            self.x += (hover_x - self.x) * 0.12
            self.y += (hover_y - self.y) * 0.12

            self.fly_timer -= 1
            if self.fly_timer <= 0:
                self.fly_state = 'fly_out'
                self.target_x = float(W + 60) if self.side == 'right' else float(-self.w - 60)

        elif self.fly_state == 'fly_out':
            dir_x = 1.0 if self.target_x > self.x else -1.0
            self.x += dir_x * fly_speed
            self.y += math.sin(self.anim_t * 0.12) * 1.5

            if (dir_x > 0 and self.x >= self.target_x) or (dir_x < 0 and self.x <= self.target_x):
                top_corner_y = 40.0
                if self.side == 'right':
                    self.side = 'left'
                    self.facing = 1
                    self.x = float(-self.w - 60)
                    if random.random() < 0.6:
                        self.target_x = 36.0
                        self.anchor_y = top_corner_y
                    else:
                        self.target_x = self.left_anchor_x
                        self.anchor_y = float(random.randint(95, GROUND_Y - self.h - 35))
                else:
                    self.side = 'right'
                    self.facing = -1
                    self.x = float(W + 60)
                    if random.random() < 0.6:
                        self.target_x = float(W - self.w - 36.0)
                        self.anchor_y = top_corner_y
                    else:
                        self.target_x = self.right_anchor_x
                        self.anchor_y = float(random.randint(95, GROUND_Y - self.h - 35))

                self.y = self.anchor_y
                self.fly_state = 'fly_in'

        elif self.fly_state == 'fly_in':
            dir_x = 1.0 if self.target_x > self.x else -1.0
            self.x += dir_x * fly_speed
            self.y += (self.anchor_y - self.y) * 0.14 + math.sin(self.anim_t * 0.1) * 1.0

            if (dir_x > 0 and self.x >= self.target_x) or (dir_x < 0 and self.x <= self.target_x):
                self.x = self.target_x
                self.y = self.anchor_y
                self.fly_state = 'hover'
                self.fly_timer = self._next_fly_delay()

        # Во время перемещения (fly_out / fly_in) босс не использует атаки
        if self.fly_state != 'hover':
            self.attack = 'idle'
            self.attack_step = 0
            self.beam_active = False
            self.beam_length = 0.0
            self.bones.clear()
            self.attack_timer = max(self.attack_timer, 28)
        else:
            self.attack_timer -= 1
            if self.attack_timer <= 0 and self.attack == 'idle':
                self.attack = self.next_attack_type
                cycle_order = ('blue_beam', 'overhead_bones', 'red_bones')
                cur_idx = cycle_order.index(self.attack) if self.attack in cycle_order else -1
                self.next_attack_type = cycle_order[(cur_idx + 1) % len(cycle_order)]
                self.attack_step = 0
                self.attack_timer = {1: 135, 2: 105, 3: 82}[self.phase]

        self._update_attacks(game)
        self.sprite = self.get_current_sprite()

    def get_eye_state(self):
        if self.attack == 'blue_beam':
            return 'blue'
        if self.attack == 'red_bones':
            return 'red'
        return 'normal'

    def get_current_sprite(self):
        eye_state = self.get_eye_state()
        return self.sprites_by_eyes[eye_state][self.facing]

    def _draw_blue_beam(self, surf):
        if self.attack != 'blue_beam':
            return

        ox, oy = self.beam_origin
        aim_end = {1: 42, 2: 34, 3: 26}[self.phase]

        if not self.beam_active and 0 < self.attack_step <= aim_end:
            tx = ox + math.cos(self.beam_angle) * 950.0
            ty = oy + math.sin(self.beam_angle) * 950.0
            aim_surf = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.line(aim_surf, (65, 195, 255, 130), (int(ox), int(oy)), (int(tx), int(ty)), 3)
            pygame.draw.circle(aim_surf, (130, 225, 255, 175), (int(ox), int(oy)), 12)
            surf.blit(aim_surf, (0, 0))
            return

        if self.beam_active and self.beam_length > 0:
            ex = ox + math.cos(self.beam_angle) * self.beam_length
            ey = oy + math.sin(self.beam_angle) * self.beam_length
            pulse = 1.0 + 0.14 * math.sin(self.attack_step * 0.9)

            beam_surf = pygame.Surface((W, H), pygame.SRCALPHA)
            pygame.draw.line(beam_surf, (20, 110, 255, 125), (int(ox), int(oy)), (int(ex), int(ey)), int(34 * pulse))
            pygame.draw.line(beam_surf, (70, 200, 255, 210), (int(ox), int(oy)), (int(ex), int(ey)), int(20 * pulse))
            pygame.draw.line(beam_surf, (225, 250, 255, 245), (int(ox), int(oy)), (int(ex), int(ey)), int(8 * pulse))
            pygame.draw.circle(beam_surf, (110, 220, 255, 210), (int(ox), int(oy)), int(20 * pulse))
            surf.blit(beam_surf, (0, 0))

    def draw(self, surf):
        for plat in self.platforms:
            plat.draw(surf)

        if self.hp > 0 or self.dying > 0:
            dx = self.x
            dy = self.y

            if self.hurt > 0:
                dx += random.uniform(-3, 3)
                dy += random.uniform(-3, 3)

            base_img = self.get_current_sprite()
            img = base_img.copy()
            if self.phase == 2:
                img.fill((235, 162, 165, 255), special_flags=pygame.BLEND_RGBA_MULT)
                tint = pygame.mask.from_surface(base_img).to_surface(
                    setcolor=(135, 12, 24, 48),
                    unsetcolor=(0, 0, 0, 0)
                ).convert_alpha()
                img.blit(tint, (0, 0))
            elif self.phase == 3:
                img.fill((215, 140, 145, 255), special_flags=pygame.BLEND_RGBA_MULT)
                tint = pygame.mask.from_surface(base_img).to_surface(
                    setcolor=(110, 6, 16, 72),
                    unsetcolor=(0, 0, 0, 0)
                ).convert_alpha()
                img.blit(tint, (0, 0))

            surf.blit(img, (int(dx), int(dy)))

            if self.hurt > 0:
                active_mask = pygame.mask.from_surface(base_img)
                flash = active_mask.to_surface(
                    setcolor=(255, 80, 80, 170),
                    unsetcolor=(0, 0, 0, 0)
                ).convert_alpha()
                surf.blit(flash, (int(dx), int(dy)))

        self._draw_blue_beam(surf)
        for bone in self.bones:
            bone.draw(surf)
        for vbone in self.volley_bones:
            vbone.draw(surf)
