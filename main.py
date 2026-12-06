import math
import random
import sys
import pygame

from controls import ACTION_LABELS, ControlSettings, key_to_label
from shared import (
    W,
    H,
    GROUND_Y,
    BOSS_SPRITE_PATH,
    BOSS_2_SPRITE_PATH,
    BOSS_ATTACK_1_PATH,
    BOSS_ATTACK_2_PATH,
    TILESET_PATH,
    BULLET_SHEET_PATH,
    get_font,
    load_sprite,
    load_ground_tile,
    load_player_bullet_sprites,
    Bullet,
    Particle,
    Player,
)
from run_and_gun import RunAndGunLevel
from boss_2 import UpwardLoopPlatform, OrbitBone, SkullBoss

# ---------- Доступные разрешения ----------
RESOLUTION_PRESETS = [
    (960, 540),
    (1280, 720),
    (1600, 900),
    (1920, 1080),
]

# ---------- Инициализация ----------
pygame.init()
screen = pygame.display.set_mode((W, H), pygame.RESIZABLE)
pygame.display.set_caption("Remshock")
clock = pygame.time.Clock()

font_big = get_font(72, True)
font_med = get_font(28)
font_small = get_font(18, True)

game_surf = pygame.Surface((W, H))
ui_surf = pygame.Surface((W, H))


# ============================================================
# БОСС
# ============================================================
class Boss:
    def __init__(
        self,
        sprite_path=BOSS_SPRITE_PATH,
        attack_1_path=BOSS_ATTACK_1_PATH,
        attack_2_path=BOSS_ATTACK_2_PATH,
    ):
        self.w, self.h = 170, 200
        self.x = 700.0
        self.y = float(GROUND_Y - self.h)
        self.max_hp = 100

        # Базовый спрайт и кадры анимации атак через единый загрузчик
        self.sprite = load_sprite(sprite_path, (self.w, self.h), (220, 60, 60))
        self.anim_a1 = load_sprite(attack_1_path, (self.w, self.h), (235, 110, 60))
        self.anim_a2 = load_sprite(attack_2_path, (self.w, self.h), (245, 65, 65))

        self.reset()
        self.mask = pygame.mask.from_surface(self.sprite)

    def reset(self):
        self.hp = self.max_hp
        self.phase = 1
        self.attack = 'idle'
        self.attack_step = 0
        self.attack_timer = 120
        self.anim_t = 0
        self.hurt = 0
        self.dying = 0

    def update(self, game):
        if self.hp <= 0:
            if self.dying == 0:
                self.dying = 90
                cx, cy = self.x + self.w / 2, self.y + self.h / 2
                for _ in range(40):
                    game.particles.append(Particle(
                        cx, cy,
                        random.uniform(-6, 6), random.uniform(-8, 4),
                        (255, 80, 80), 45))
            self.dying -= 1
            if self.dying <= 0 and game.state in ('boss', 'boss_2'):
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
                    (255, 215, 0), 40))
        if self.hp < self.max_hp * 0.25 and self.phase == 2:
            self.phase = 3
            game.screen_shake = 20
            for _ in range(25):
                game.particles.append(Particle(
                    self.x + self.w / 2, self.y + self.h / 2,
                    random.uniform(-6, 6), random.uniform(-8, 4),
                    (255, 48, 48), 40))

        self.attack_timer -= 1
        if self.attack_timer <= 0:
            self.attack = random.choice(['slam', 'spread', 'rain'])
            self.attack_step = 0
            self.attack_timer = {1: 140, 2: 100, 3: 75}[self.phase]

        p = game.player

        # ---- SLAM: замах (a1) -> удар с волнами (a2) ----
        if self.attack == 'slam':
            self.attack_step += 1
            if self.attack_step == 50:
                bx = p.x + p.w / 2
                for _ in range(3):
                    game.boss_bullets.append(Bullet(
                        bx + random.uniform(-40, 40), GROUND_Y - 10,
                        random.uniform(-3, 3), random.uniform(-12, -8),
                        15, gravity=0.4, life=120))

        # ---- SPREAD: чередование кадров a1 / a2 при выстреле веером ----
        elif self.attack == 'spread':
            if self.attack_step > 10 and self.attack_step % 15 == 0 and self.attack_step < 90:
                cx, cy = self.x + self.w / 2, self.y + self.h / 2
                ang = math.atan2(p.y + p.h / 2 - cy, p.x + p.w / 2 - cx)
                count = 3 if self.phase >= 1 else 2
                spread = 1.2
                for i in range(count):
                    a = ang + (i - (count - 1) / 2) * (spread / max(1, count - 1))
                    game.boss_bullets.append(Bullet(
                        cx, cy, math.cos(a) * 7, math.sin(a) * 7,
                        12, gravity=0, life=180))
            self.attack_step += 1

        # ---- RAIN: дождь сверху ----
        elif self.attack == 'rain':
            if self.attack_step > 10 and self.attack_step % 8 == 0 and self.attack_step < 100:
                game.boss_bullets.append(Bullet(
                    random.uniform(100, W - 100), -20,
                    0, 6, 10, gravity=0.15, life=200))
            self.attack_step += 1

    def get_current_sprite(self):
        """Подбирает спрайт босса под текущую атаку и шаг анимации."""
        if self.attack == 'slam':
            # Во время предупреждения/замаха (20..49) — кадр a1, в момент удара и сразу после (50..72) — кадр a2
            if 20 <= self.attack_step < 50:
                return self.anim_a1
            if 50 <= self.attack_step <= 72:
                return self.anim_a2
        elif self.attack == 'spread':
            # В активной фазе веера (10..95) чередуем a1 и a2 каждые 8 кадров
            if 10 < self.attack_step <= 95:
                return self.anim_a1 if ((self.attack_step // 8) % 2 == 0) else self.anim_a2
        return self.sprite

    def draw(self, surf):
        if self.hp <= 0 and self.dying <= 0:
            return

        dx = self.x
        dy = self.y + math.sin(self.anim_t * 0.05) * 6

        # Небольшой рывок вниз при ударе slam
        if self.attack == 'slam' and 50 <= self.attack_step <= 62:
            dy += 10

        if self.hurt > 0:
            dx += random.uniform(-3, 3)
            dy += random.uniform(-3, 3)

        base_img = self.get_current_sprite()
        img = base_img.copy()
        if self.phase == 2:
            img.fill((255, 190, 170, 255), special_flags=pygame.BLEND_RGBA_MULT)
        elif self.phase == 3:
            img.fill((255, 110, 110, 255), special_flags=pygame.BLEND_RGBA_MULT)

        surf.blit(img, (int(dx), int(dy)))

        if self.hurt > 0:
            active_mask = pygame.mask.from_surface(base_img)
            flash = active_mask.to_surface(
                setcolor=(255, 90, 90, 170),
                unsetcolor=(0, 0, 0, 0)
            ).convert_alpha()
            surf.blit(flash, (int(dx), int(dy)))

        # Предупреждение о SLAM: пульсирующий красный круг-сигнал перед ударом
        if self.attack == 'slam' and 20 < self.attack_step < 50:
            cx = dx + self.w / 2
            cy = dy - 18
            r = max(12.0, 26.0 + math.sin(self.attack_step * 0.45) * 8.0)
            diam = int(r * 2)
            s = pygame.Surface((diam, diam), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 45, 45, 135), (int(r), int(r)), int(r))
            pygame.draw.circle(s, (255, 140, 140, 210), (int(r), int(r)), int(r), 3)
            surf.blit(s, (int(cx - r), int(cy - r)))


# ============================================================
# ИГРА
# ============================================================
class Game:
    def __init__(self):
        self.controls = ControlSettings()
        self.listening_action = None
        self.controls_status_timer = 0
        self.controls_status_text = ""
        self.resolutions = list(RESOLUTION_PRESETS)
        self.res_index = 0
        self.fullscreen = False
        self.windowed_size = (W, H)
        self.player = Player()
        self.boss = Boss()
        self.run_and_gun_level = RunAndGunLevel(screens=4)
        self.bullets = []
        self.boss_bullets = []
        self.particles = []
        self.state = 'menu'
        self.last_mode = 'boss'
        self.selected_boss_mode = 'boss'
        self.screen_shake = 0
        self.running = True
        self.boss_1 = self.boss
        self.boss_2 = SkullBoss()
        self.menu_buttons = {
            'play': pygame.Rect(W // 2 - 150, 168, 300, 42),
            'boss_2': pygame.Rect(W // 2 - 150, 216, 300, 42),
            'run_gun': pygame.Rect(W // 2 - 150, 264, 300, 42),
            'controls': pygame.Rect(W // 2 - 150, 312, 300, 42),
            'authors': pygame.Rect(W // 2 - 150, 360, 300, 42),
            'exit': pygame.Rect(W // 2 - 150, 408, 300, 42),
        }
        self.ground_tile = load_ground_tile(TILESET_PATH, H - GROUND_Y)
        self.bullet_right, self.bullet_left = load_player_bullet_sprites(BULLET_SHEET_PATH, scale=2)

    def start_boss_fight(self, reset_hp=True, boss_mode='boss'):
        hp_backup = self.player.hp
        self.player.reset()
        if not reset_hp and hp_backup > 0:
            self.player.hp = min(self.player.max_hp, hp_backup)
        self.boss = self.boss_2 if boss_mode == 'boss_2' else self.boss_1
        self.boss.reset()
        self.bullets.clear()
        self.boss_bullets.clear()
        self.particles.clear()
        self.state = boss_mode
        self.last_mode = boss_mode
        self.screen_shake = 0

    def start_run_and_gun(self):
        self.player.reset()
        self.player.x = 120.0
        self.boss.reset()
        self.run_and_gun_level.reset()
        self.bullets.clear()
        self.boss_bullets.clear()
        self.particles.clear()
        self.state = 'run_and_gun'
        self.last_mode = 'run_and_gun'
        self.screen_shake = 0

    def on_run_and_gun_complete(self):
        self.start_boss_fight(reset_hp=False, boss_mode=self.selected_boss_mode)

    def reset(self):
        if self.last_mode == 'run_and_gun':
            self.start_run_and_gun()
        elif self.last_mode == 'boss_2':
            self.start_boss_fight(reset_hp=True, boss_mode='boss_2')
        else:
            self.start_boss_fight(reset_hp=True, boss_mode='boss')

    def _get_controls_layout(self):
        row_h = 38
        start_y = 116
        rows = []
        for idx, (action, label) in enumerate(ACTION_LABELS):
            ry = start_y + idx * row_h
            btn_rect = pygame.Rect(W // 2 + 60, ry, 180, 32)
            rows.append((action, label, ry, btn_rect))
        reset_rect = pygame.Rect(W // 2 - 220, H - 86, 200, 44)
        back_rect = pygame.Rect(W // 2 + 20, H - 86, 200, 44)
        return rows, reset_rect, back_rect

    def _set_controls_status(self, text, duration=150):
        self.controls_status_text = text
        self.controls_status_timer = duration

    def get_viewport(self):
        out_w, out_h = screen.get_size()
        scale = min(out_w / W, out_h / H)
        draw_w = max(1, int(round(W * scale)))
        draw_h = max(1, int(round(H * scale)))
        offset_x = (out_w - draw_w) // 2
        offset_y = (out_h - draw_h) // 2
        return offset_x, offset_y, draw_w, draw_h, scale

    def screen_to_virtual(self, pos):
        ox, oy, dw, dh, _ = self.get_viewport()
        vx = (pos[0] - ox) * (W / dw)
        vy = (pos[1] - oy) * (H / dh)
        return int(round(vx)), int(round(vy))

    def apply_display_mode(self):
        global screen
        if self.fullscreen:
            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            rw, rh = self.windowed_size
            screen = pygame.display.set_mode((rw, rh), pygame.RESIZABLE)

    def cycle_resolution(self, step=1):
        if self.fullscreen:
            self.fullscreen = False
        self.res_index = (self.res_index + step) % len(self.resolutions)
        self.windowed_size = self.resolutions[self.res_index]
        self.apply_display_mode()

    def toggle_fullscreen(self):
        if not self.fullscreen:
            cur_w, cur_h = screen.get_size()
            if (cur_w, cur_h) not in self.resolutions and cur_w > 0 and cur_h > 0:
                self.windowed_size = (cur_w, cur_h)
            else:
                self.windowed_size = self.resolutions[self.res_index]
            self.fullscreen = True
        else:
            self.fullscreen = False
        self.apply_display_mode()

    def _get_controls_ui_rects(self):
        res_btn = pygame.Rect(W // 2 - 240, 82, 290, 32)
        fs_btn = pygame.Rect(W // 2 + 64, 82, 176, 32)
        row_h = 34
        start_y = 124
        rows = []
        for idx, (action, label) in enumerate(ACTION_LABELS):
            ry = start_y + idx * row_h
            btn_rect = pygame.Rect(W // 2 + 60, ry, 180, 28)
            rows.append((action, label, ry, btn_rect))
        reset_rect = pygame.Rect(W // 2 - 220, H - 84, 200, 42)
        back_rect = pygame.Rect(W // 2 + 20, H - 84, 200, 42)
        return res_btn, fs_btn, rows, reset_rect, back_rect

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.VIDEORESIZE:
                if not self.fullscreen and event.w >= 320 and event.h >= 180:
                    self.windowed_size = (event.w, event.h)
                    self.apply_display_mode()
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11 or (
                    event.key == pygame.K_RETURN and (event.mod & pygame.KMOD_ALT)
                ):
                    self.toggle_fullscreen()
                    continue

                if self.state == 'controls' and self.listening_action is not None:
                    if event.key == pygame.K_ESCAPE:
                        self.listening_action = None
                        self._set_controls_status("Назначение отменено", 110)
                    else:
                        action_name = self.listening_action
                        ok = self.controls.set_binding(action_name, event.key)
                        self.listening_action = None
                        if ok:
                            self._set_controls_status(
                                f"Сохранено в {self.controls.filepath}: {key_to_label(event.key)}",
                                150,
                            )
                        else:
                            self._set_controls_status("Эта клавиша зарезервирована", 130)
                    continue

                if event.key == pygame.K_ESCAPE:
                    if self.state in ('authors', 'controls', 'boss', 'boss_2', 'run_and_gun'):
                        self.listening_action = None
                        self.state = 'menu'
                    else:
                        self.running = False
                if event.key == pygame.K_r and self.state in ('win', 'lose'):
                    self.reset()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                vpos = self.screen_to_virtual(event.pos)
                if self.state == 'menu':
                    if self.menu_buttons['play'].collidepoint(vpos):
                        self.selected_boss_mode = 'boss'
                        self.start_boss_fight(reset_hp=True, boss_mode='boss')
                    elif self.menu_buttons['boss_2'].collidepoint(vpos):
                        self.selected_boss_mode = 'boss_2'
                        self.start_boss_fight(reset_hp=True, boss_mode='boss_2')
                    elif self.menu_buttons['run_gun'].collidepoint(vpos):
                        self.start_run_and_gun()
                    elif self.menu_buttons['controls'].collidepoint(vpos):
                        self.listening_action = None
                        self.state = 'controls'
                    elif self.menu_buttons['authors'].collidepoint(vpos):
                        self.state = 'authors'
                    elif self.menu_buttons['exit'].collidepoint(vpos):
                        self.running = False
                elif self.state == 'controls':
                    res_btn, fs_btn, rows, reset_rect, back_rect = self._get_controls_ui_rects()
                    if res_btn.collidepoint(vpos):
                        self.listening_action = None
                        self.cycle_resolution(1)
                        rw, rh = self.windowed_size
                        self._set_controls_status(f"Разрешение: {rw}x{rh}", 140)
                    elif fs_btn.collidepoint(vpos):
                        self.listening_action = None
                        self.toggle_fullscreen()
                        mode_lbl = "Полный экран" if self.fullscreen else f"Окно {self.windowed_size[0]}x{self.windowed_size[1]}"
                        self._set_controls_status(f"Режим экрана: {mode_lbl}", 140)
                    else:
                        clicked_binding = False
                        for action, _, _, btn_rect in rows:
                            if btn_rect.collidepoint(vpos):
                                self.listening_action = action
                                self._set_controls_status("Нажми новую клавишу...", 600)
                                clicked_binding = True
                                break
                        if not clicked_binding:
                            if reset_rect.collidepoint(vpos):
                                self.listening_action = None
                                self.controls.reset_defaults()
                                self._set_controls_status(
                                    f"Сброшено на WASD / X / Q и сохранено в {self.controls.filepath}",
                                    160,
                                )
                            elif back_rect.collidepoint(vpos):
                                self.listening_action = None
                                self.controls.save()
                                self.state = 'menu'
                elif self.state == 'authors':
                    back_rect = pygame.Rect(30, H - 90, 180, 52)
                    if back_rect.collidepoint(vpos):
                        self.state = 'menu'

    def update(self):
        if self.state in ('boss', 'boss_2'):
            keys = pygame.key.get_pressed()
            prev_bottom = self.player.y + self.player.h - self.player.vy
            self.player.update(keys, self)
            if self.state == 'boss_2' and hasattr(self.boss, 'platforms'):
                curr_bottom = self.player.y + self.player.h
                p_rect = pygame.Rect(int(self.player.x), int(self.player.y), self.player.w, self.player.h)
                if self.player.vy >= 0:
                    for plat in self.boss.platforms:
                        r = plat.rect
                        if (
                            p_rect.right > r.left + 6
                            and p_rect.left < r.right - 6
                            and prev_bottom <= r.top + 12
                            and curr_bottom >= r.top
                        ):
                            self.player.y = float(r.top - self.player.h)
                            self.player.vy = 0.0
                            self.player.on_ground = True
                            break
            self.player.sync_walk_animation()
            self.boss.update(self)
            self.update_bullets()
        elif self.state == 'run_and_gun':
            keys = pygame.key.get_pressed()
            self.player.update(keys, self)
            self.run_and_gun_level.update(keys, self)
            self.update_player_bullets()
        self.update_particles()
        if self.controls_status_timer > 0:
            self.controls_status_timer -= 1
        self.screen_shake = max(0, self.screen_shake * 0.85)
        if self.screen_shake < 0.5:
            self.screen_shake = 0

    def update_player_bullets(self):
        alive = []
        bs = self.boss
        max_x = (
            self.run_and_gun_level.level_width + 20
            if self.state == 'run_and_gun'
            else W + 20
        )
        for b in self.bullets:
            b.x += b.vx
            b.y += b.vy
            if b.x < -20 or b.x > max_x:
                continue
            if self.state in ('boss', 'boss_2') and bs.hp > 0 and                b.x + b.r > bs.x and b.x - b.r < bs.x + bs.w and                b.y + b.r > bs.y and b.y - b.r < bs.y + bs.h:
                bs.hp = max(0, bs.hp - 1)
                bs.hurt = 6
                for _ in range(6):
                    self.particles.append(Particle(
                        b.x, b.y,
                        random.uniform(-3, 3), random.uniform(-4, 2),
                        (0, 240, 170), 20))
                continue
            alive.append(b)
        self.bullets = alive

    def update_bullets(self):
        self.update_player_bullets()

        alive_b = []
        p = self.player
        for b in self.boss_bullets:
            b.x += b.vx
            b.vy += b.gravity
            b.y += b.vy
            b.life -= 1
            if b.life <= 0 or b.y > H + 50 or b.x < -50 or b.x > W + 50:
                continue
            if p.alive and p.invuln == 0:
                dx = b.x - (p.x + p.w / 2)
                dy = b.y - (p.y + p.h / 2)
                if math.hypot(dx, dy) < b.r + 20:
                    p.hit(self)
                    continue
            alive_b.append(b)
        self.boss_bullets = alive_b

    def update_particles(self):
        alive = []
        for pt in self.particles:
            pt.x += pt.vx
            pt.y += pt.vy
            pt.vy += 0.3
            pt.life -= 1
            if pt.life > 0:
                alive.append(pt)
        self.particles = alive

    def _present_virtual_surface(self, src_surf, shake_x=0.0, shake_y=0.0):
        ox, oy, dw, dh, scale = self.get_viewport()
        screen.fill((0, 0, 0))
        scaled = pygame.transform.smoothscale(src_surf, (dw, dh)) if scale != 1.0 else src_surf
        sx = int(round(shake_x * scale))
        sy = int(round(shake_y * scale))
        screen.blit(scaled, (ox + sx, oy + sy))

    # ---------- Отрисовка ----------
    def draw(self):
        if self.state in ('menu', 'authors', 'controls'):
            self.draw_menu_screen()
            return

        sx = random.uniform(-self.screen_shake, self.screen_shake) if self.screen_shake > 0 else 0
        sy = random.uniform(-self.screen_shake, self.screen_shake) if self.screen_shake > 0 else 0

        cam_x = int(self.run_and_gun_level.camera_x) if self.state == 'run_and_gun' else 0
        self.draw_background(game_surf, cam_x)

        if self.state == 'run_and_gun':
            self.run_and_gun_level.draw(game_surf)
        else:
            self.boss.draw(game_surf)

        self.draw_bullets(game_surf, cam_x)
        self.player.draw(game_surf, offset_x=cam_x)
        self.draw_particles(game_surf, cam_x)
        self.draw_ui(game_surf)
        if self.state in ('win', 'lose'):
            self.draw_end_screen(game_surf)

        self._present_virtual_surface(game_surf, sx, sy)

    def draw_menu_screen(self):
        for y in range(H):
            t = y / H
            color = (int(24 + 40 * t), int(18 + 20 * t), int(38 + 25 * t))
            pygame.draw.line(ui_surf, color, (0, y), (W, y))
        for i in range(35):
            x = (i * 83) % W
            y = (i * 47) % H
            pygame.draw.circle(ui_surf, (90, 80, 110), (x, y), 2)

        mouse_pos = self.screen_to_virtual(pygame.mouse.get_pos())

        if self.state == 'menu':
            title = font_big.render('REMSHOCK', True, (255, 220, 130))
            ui_surf.blit(title, (W // 2 - title.get_width() // 2, 54))
            subtitle = font_med.render('BOSS & RUN & GUN', True, (220, 220, 230))
            ui_surf.blit(subtitle, (W // 2 - subtitle.get_width() // 2, 126))

            labels = [
                ('play', 'БОСС I'),
                ('boss_2', 'БОСС II'),
                ('run_gun', 'RUN & GUN'),
                ('controls', 'УПРАВЛЕНИЕ'),
                ('authors', 'АВТОРЫ'),
                ('exit', 'ВЫХОД'),
            ]
            for key, label in labels:
                rect = self.menu_buttons[key]
                hovered = rect.collidepoint(mouse_pos)
                fill = (190, 135, 55) if hovered else (115, 75, 45)
                pygame.draw.rect(ui_surf, (20, 15, 20), rect.inflate(6, 6), border_radius=12)
                pygame.draw.rect(ui_surf, fill, rect, border_radius=10)
                pygame.draw.rect(ui_surf, (255, 225, 160), rect, 3, border_radius=10)
                text_surf = font_med.render(label, True, (255, 255, 255))
                ui_surf.blit(text_surf, (rect.centerx - text_surf.get_width() // 2,
                                         rect.centery - text_surf.get_height() // 2))
            cur_w, cur_h = screen.get_size()
            mode_txt = "FULLSCREEN" if self.fullscreen else f"{cur_w}x{cur_h}"
            hint = font_small.render(f'Экран: {mode_txt} | F11 — полный экран', True, (180, 180, 190))
            ui_surf.blit(hint, (W // 2 - hint.get_width() // 2, H - 35))
        elif self.state == 'controls':
            heading = font_med.render('НАСТРОЙКИ УПРАВЛЕНИЯ И ЭКРАНА', True, (255, 220, 130))
            ui_surf.blit(heading, (W // 2 - heading.get_width() // 2, 42))

            res_btn, fs_btn, rows, reset_rect, back_rect = self._get_controls_ui_rects()
            rw, rh = self.windowed_size

            for rect, text in [
                (res_btn, f"Разрешение: {rw}x{rh}"),
                (fs_btn, "Полный экран: ВКЛ" if self.fullscreen else "Полный экран: ВЫКЛ"),
            ]:
                hovered = rect.collidepoint(mouse_pos)
                fill = (190, 135, 55) if hovered else (115, 75, 45)
                pygame.draw.rect(ui_surf, (18, 14, 22), rect.inflate(4, 4), border_radius=8)
                pygame.draw.rect(ui_surf, fill, rect, border_radius=6)
                pygame.draw.rect(ui_surf, (255, 225, 160), rect, 2, border_radius=6)
                t_surf = font_small.render(text, True, (255, 255, 255))
                ui_surf.blit(t_surf, (rect.centerx - t_surf.get_width() // 2,
                                      rect.centery - t_surf.get_height() // 2))

            for action, label, ry, btn_rect in rows:
                lbl_surf = font_small.render(label, True, (235, 235, 245))
                ui_surf.blit(lbl_surf, (W // 2 - 240, ry + 4))

                is_listening = (self.listening_action == action)
                hovered = btn_rect.collidepoint(mouse_pos)
                if is_listening:
                    btn_fill = (210, 85, 65)
                    btn_text = "НАЖМИ КЛАВИШУ..."
                else:
                    btn_fill = (190, 135, 55) if hovered else (115, 75, 45)
                    btn_text = key_to_label(self.controls.get(action))

                pygame.draw.rect(ui_surf, (18, 14, 22), btn_rect.inflate(4, 4), border_radius=8)
                pygame.draw.rect(ui_surf, btn_fill, btn_rect, border_radius=6)
                pygame.draw.rect(ui_surf, (255, 225, 160), btn_rect, 2, border_radius=6)
                val_surf = font_small.render(btn_text, True, (255, 255, 255))
                ui_surf.blit(val_surf, (btn_rect.centerx - val_surf.get_width() // 2,
                                        btn_rect.centery - val_surf.get_height() // 2))

            for rect, text in [(reset_rect, 'СБРОС'), (back_rect, 'НАЗАД')]:
                hovered = rect.collidepoint(mouse_pos)
                fill = (190, 135, 55) if hovered else (115, 75, 45)
                pygame.draw.rect(ui_surf, (20, 15, 20), rect.inflate(4, 4), border_radius=10)
                pygame.draw.rect(ui_surf, fill, rect, border_radius=8)
                pygame.draw.rect(ui_surf, (255, 225, 160), rect, 2, border_radius=8)
                t_surf = font_small.render(text, True, (255, 255, 255))
                ui_surf.blit(t_surf, (rect.centerx - t_surf.get_width() // 2,
                                      rect.centery - t_surf.get_height() // 2))

            status_msg = (
                self.controls_status_text
                if self.controls_status_timer > 0
                else f"Файл сохранения: {self.controls.filepath}"
            )
            status_surf = font_small.render(status_msg, True, (185, 225, 195))
            ui_surf.blit(status_surf, (W // 2 - status_surf.get_width() // 2, H - 34))
        else:
            title = font_big.render('REMSHOCK', True, (255, 220, 130))
            ui_surf.blit(title, (W // 2 - title.get_width() // 2, 65))
            subtitle = font_med.render('BOSS & RUN & GUN', True, (220, 220, 230))
            ui_surf.blit(subtitle, (W // 2 - subtitle.get_width() // 2, 145))

            heading = font_big.render('АВТОРЫ', True, (255, 220, 130))
            ui_surf.blit(heading, (W // 2 - heading.get_width() // 2, 185))

            names = ['Разработчики Remshock', 'Валерий Жаков', 'Михаил Вэй', 'Дима Южаков']
            for i, name in enumerate(names):
                txt = font_med.render(name, True, (255, 255, 255))
                ui_surf.blit(txt, (W // 2 - txt.get_width() // 2, 270 + i * 45))
            back_rect = pygame.Rect(30, H - 90, 180, 52)
            hovered = back_rect.collidepoint(mouse_pos)
            fill = (190, 135, 55) if hovered else (115, 75, 45)
            pygame.draw.rect(ui_surf, fill, back_rect, border_radius=10)
            pygame.draw.rect(ui_surf, (255, 225, 160), back_rect, 3, border_radius=10)
            back_txt = font_med.render('НАЗАД', True, (255, 255, 255))
            ui_surf.blit(back_txt, (back_rect.centerx - back_txt.get_width() // 2,
                                    back_rect.centery - back_txt.get_height() // 2))
            hint = font_small.render('Также можно нажать ESC', True, (180, 180, 190))
            ui_surf.blit(hint, (W // 2 - hint.get_width() // 2, H - 35))

        self._present_virtual_surface(ui_surf)

    def draw_background(self, surf, cam_x=0):
        if self.state == 'boss_2':
            phase = self.boss.phase
            if phase == 1:
                top, bot = (14, 12, 24), (42, 18, 34)
            elif phase == 2:
                top, bot = (20, 10, 18), (68, 16, 28)
            else:
                top, bot = (10, 6, 12), (95, 12, 22)
        else:
            phase = self.boss.phase if self.state == 'boss' else 1
            if phase == 1:
                top, bot = (135, 206, 235), (244, 208, 63)
            elif phase == 2:
                top, bot = (230, 126, 34), (192, 57, 43)
            else:
                top, bot = (44, 24, 16), (139, 0, 0)

        for y in range(H):
            t = y / H
            col = (int(top[0] + (bot[0] - top[0]) * t),
                   int(top[1] + (bot[1] - top[1]) * t),
                   int(top[2] + (bot[2] - top[2]) * t))
            pygame.draw.line(surf, col, (0, y), (W, y))

        anim_t = self.boss.anim_t if self.state in ('boss', 'boss_2') else self.player.anim_t
        if self.state == 'boss_2':
            cloud_col = (34, 26, 42, 145) if phase == 1 else ((48, 20, 34, 155) if phase == 2 else (62, 14, 24, 165))
        else:
            cloud_col = (255, 255, 255, 180) if phase == 1 else (60, 30, 30, 180)
        for i in range(5):
            cx = ((i * 240 + anim_t * 0.3 - cam_x * 0.35) % (W + 200)) - 100
            cy = 80 + i * 25
            s = pygame.Surface((180, 60), pygame.SRCALPHA)
            pygame.draw.ellipse(s, cloud_col, (0, 10, 100, 50))
            pygame.draw.ellipse(s, cloud_col, (40, 5, 80, 50))
            pygame.draw.ellipse(s, cloud_col, (80, 10, 100, 50))
            surf.blit(s, (int(cx - 90), int(cy - 30)))

        if self.state == 'run_and_gun':
            self.run_and_gun_level.draw_ground(surf, self.ground_tile, cam_x)
        else:
            tile_w = self.ground_tile.get_width()
            for x in range(0, W, tile_w):
                piece = self.ground_tile.copy()
                if self.state == 'boss_2':
                    if phase == 1:
                        piece.fill((95, 82, 105, 255), special_flags=pygame.BLEND_RGBA_MULT)
                    elif phase == 2:
                        piece.fill((110, 62, 76, 255), special_flags=pygame.BLEND_RGBA_MULT)
                    else:
                        piece.fill((120, 38, 48, 255), special_flags=pygame.BLEND_RGBA_MULT)
                else:
                    if phase == 2:
                        piece.fill((255, 160, 140, 255), special_flags=pygame.BLEND_RGBA_MULT)
                    elif phase == 3:
                        piece.fill((140, 60, 60, 255), special_flags=pygame.BLEND_RGBA_MULT)
                surf.blit(piece, (x, GROUND_Y))
            pygame.draw.line(surf, (0, 0, 0), (0, GROUND_Y), (W, GROUND_Y), 3)

    def draw_bullets(self, surf, offset_x=0):
        for b in self.bullets:
            sx = int(b.x - offset_x)
            sy = int(b.y)
            if self.bullet_right:
                angle_deg = -math.degrees(math.atan2(b.vy, b.vx))
                img = pygame.transform.rotate(self.bullet_right, angle_deg)
                surf.blit(img, img.get_rect(center=(sx, sy)))
            else:
                pygame.draw.circle(surf, (0, 0, 0), (sx, sy), b.r)

        if self.state in ('boss', 'boss_2'):
            for b in self.boss_bullets:
                pygame.draw.circle(surf, (0, 255, 0), (int(b.x), int(b.y)), b.r)
                pygame.draw.circle(surf, (0, 0, 0), (int(b.x), int(b.y)), b.r, 3)
                pygame.draw.circle(surf, (232, 180, 255),
                                   (int(b.x - b.r // 4), int(b.y - b.r // 4)), b.r // 2)

    def draw_particles(self, surf, offset_x=0):
        for p in self.particles:
            alpha = max(0, min(255, int(p.life / p.max_life * 255)))
            s = pygame.Surface((6, 6), pygame.SRCALPHA)
            pygame.draw.rect(s, (*p.color, alpha), (0, 0, 6, 6))
            surf.blit(s, (int(p.x - offset_x - 3), int(p.y - 3)))

    def draw_ui(self, surf):
        for i in range(self.player.max_hp):
            self.draw_heart(surf, 30 + i * 45, 30, i < self.player.hp)

        if self.state in ('boss', 'boss_2'):
            bw, bh = 500, 26
            bx = W // 2 - bw // 2
            by = 30
            pygame.draw.rect(surf, (0, 0, 0), (bx - 3, by - 3, bw + 6, bh + 6))
            pygame.draw.rect(surf, (58, 26, 26), (bx, by, bw, bh))

            frac = max(0, self.boss.hp / self.boss.max_hp)
            if self.boss.phase == 1:
                c = (231, 76, 60)
            elif self.boss.phase == 2:
                c = (192, 57, 43)
            else:
                c = (139, 0, 0)
            pygame.draw.rect(surf, c, (bx, by, int(bw * frac), bh))
            pygame.draw.rect(surf, (255, 255, 255, 80), (bx, by, int(bw * frac), bh // 3))
            pygame.draw.rect(surf, (255, 255, 255), (bx, by, bw, bh), 2)

            boss_title = "SKULL OF THE ABYSS" if self.state == 'boss_2' else "THE VISCOUS"
            label = font_small.render(boss_title, True, (255, 255, 255))
            surf.blit(label, (W // 2 - label.get_width() // 2, by - 22))
        elif self.state == 'run_and_gun':
            pw, ph = 340, 16
            px = W // 2 - pw // 2
            py = 34
            goal_x = max(1.0, float(self.run_and_gun_level.goal_rect.x))
            progress = max(0.0, min(1.0, self.player.x / goal_x))

            pygame.draw.rect(surf, (0, 0, 0), (px - 2, py - 2, pw + 4, ph + 4), border_radius=6)
            pygame.draw.rect(surf, (45, 45, 55), (px, py, pw, ph), border_radius=4)
            pygame.draw.rect(surf, (255, 215, 0), (px, py, int(pw * progress), ph), border_radius=4)
            pygame.draw.rect(surf, (255, 255, 255), (px, py, pw, ph), 2, border_radius=4)

            lvl_label = font_small.render("RUN & GUN: РАЗЛОМ НАД БЕЗДНОЙ", True, (255, 255, 255))
            surf.blit(lvl_label, (W // 2 - lvl_label.get_width() // 2, 12))

    def draw_heart(self, surf, x, y, filled):
        color = (255, 48, 80, 255) if filled else (55, 55, 62, 255)
        outline_col = (0, 0, 0, 255)

        sw, sh = 40, 36
        cx, cy = sw // 2, 13
        r = 8

        def stamp_heart(target, col):
            pygame.draw.circle(target, col, (cx - 6, cy), r)
            pygame.draw.circle(target, col, (cx + 6, cy), r)
            pygame.draw.polygon(target, col, [
                (cx - 14, cy + 2),
                (cx + 14, cy + 2),
                (cx, cy + 18),
            ])

        outline_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, -2), (-2, 2), (2, 2)]:
            temp = pygame.Surface((sw, sh), pygame.SRCALPHA)
            stamp_heart(temp, outline_col)
            outline_surf.blit(temp, (dx, dy))

        fill_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        stamp_heart(fill_surf, color)

        if filled:
            pygame.draw.circle(fill_surf, (255, 175, 190, 190), (cx - 7, cy - 2), 3)

        heart_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        heart_surf.blit(outline_surf, (0, 0))
        heart_surf.blit(fill_surf, (0, 0))

        surf.blit(heart_surf, (int(x - sw // 2), int(y - 14)))

    def draw_end_screen(self, surf):
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        surf.blit(overlay, (0, 0))

        if self.state == 'win':
            t = font_big.render("ПОБЕДА!", True, (255, 215, 0))
            s = font_med.render("Босс повержен!", True, (255, 255, 255))
        else:
            t = font_big.render("GAME OVER", True, (255, 48, 48))
            s = font_med.render("Ты пал в бою...", True, (255, 255, 255))

        surf.blit(t, (W // 2 - t.get_width() // 2, H // 2 - 60))
        surf.blit(s, (W // 2 - s.get_width() // 2, H // 2 + 30))

        hint = font_small.render("Нажми R чтобы начать заново", True, (170, 170, 170))
        surf.blit(hint, (W // 2 - hint.get_width() // 2, H // 2 + 100))


# ============================================================
# ЗАПУСК
# ============================================================
def main():
    game = Game()
    while game.running:
        game.handle_events()
        game.update()
        game.draw()
        pygame.display.flip()
        clock.tick(60)
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
