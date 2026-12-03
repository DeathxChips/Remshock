import math
import random
import sys
import pygame

from shared import (
    W,
    H,
    GROUND_Y,
    BOSS_SPRITE_PATH,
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

# ---------- Инициализация ----------
pygame.init()
screen = pygame.display.set_mode((W, H))
pygame.display.set_caption("Remshock")
clock = pygame.time.Clock()

font_big = get_font(72, True)
font_med = get_font(28)
font_small = get_font(18, True)

game_surf = pygame.Surface((W, H))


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
            if self.dying <= 0 and game.state == 'boss':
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

        # Предупреждение о SLAM
        if self.attack == 'slam' and 20 < self.attack_step < 50:
            cx = self.x + self.w / 2
            cy = self.y + self.h / 2
            r = 30 + math.sin(self.attack_step * 0.5) * 10
            s = pygame.Surface((int(r * 2), int(r * 2)), pygame.SRCALPHA)
            pygame.draw.circle(s, (255, 0, 0, 128), (int(r), int(r)), int(r))
            surf.blit(s, (int(cx - r), int(cy - 180 - r)))


# ============================================================
# ИГРА
# ============================================================
class Game:
    def __init__(self):
        self.player = Player()
        self.boss = Boss()
        self.run_and_gun_level = RunAndGunLevel(screens=4)
        self.bullets = []
        self.boss_bullets = []
        self.particles = []
        self.state = 'menu'
        self.last_mode = 'boss'
        self.screen_shake = 0
        self.running = True
        self.menu_buttons = {
            'play': pygame.Rect(W // 2 - 150, 200, 300, 52),
            'run_gun': pygame.Rect(W // 2 - 150, 264, 300, 52),
            'authors': pygame.Rect(W // 2 - 150, 328, 300, 52),
            'exit': pygame.Rect(W // 2 - 150, 392, 300, 52),
        }
        self.ground_tile = load_ground_tile(TILESET_PATH, H - GROUND_Y)
        self.bullet_right, self.bullet_left = load_player_bullet_sprites(BULLET_SHEET_PATH, scale=2)

    def start_boss_fight(self, reset_hp=True):
        hp_backup = self.player.hp
        self.player.reset()
        if not reset_hp and hp_backup > 0:
            self.player.hp = min(self.player.max_hp, hp_backup)
        self.boss.reset()
        self.bullets.clear()
        self.boss_bullets.clear()
        self.particles.clear()
        self.state = 'boss'
        self.last_mode = 'boss'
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
        self.start_boss_fight(reset_hp=False)

    def reset(self):
        if self.last_mode == 'run_and_gun':
            self.start_run_and_gun()
        else:
            self.start_boss_fight(reset_hp=True)

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.state in ('authors', 'boss', 'run_and_gun'):
                        self.state = 'menu'
                    else:
                        self.running = False
                if event.key == pygame.K_r and self.state in ('win', 'lose'):
                    self.reset()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.state == 'menu':
                    if self.menu_buttons['play'].collidepoint(event.pos):
                        self.start_boss_fight(reset_hp=True)
                    elif self.menu_buttons['run_gun'].collidepoint(event.pos):
                        self.start_run_and_gun()
                    elif self.menu_buttons['authors'].collidepoint(event.pos):
                        self.state = 'authors'
                    elif self.menu_buttons['exit'].collidepoint(event.pos):
                        self.running = False
                elif self.state == 'authors':
                    back_rect = pygame.Rect(30, H - 90, 180, 52)
                    if back_rect.collidepoint(event.pos):
                        self.state = 'menu'

    def update(self):
        if self.state == 'boss':
            keys = pygame.key.get_pressed()
            self.player.update(keys, self)
            self.player.sync_walk_animation()
            self.boss.update(self)
            self.update_bullets()
        elif self.state == 'run_and_gun':
            keys = pygame.key.get_pressed()
            self.player.update(keys, self)
            self.run_and_gun_level.update(keys, self)
            self.update_player_bullets()
        self.update_particles()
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
            if self.state == 'boss' and bs.hp > 0 and \
               b.x + b.r > bs.x and b.x - b.r < bs.x + bs.w and \
               b.y + b.r > bs.y and b.y - b.r < bs.y + bs.h:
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

    # ---------- Отрисовка ----------
    def draw(self):
        if self.state in ('menu', 'authors'):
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

        screen.fill((0, 0, 0))
        screen.blit(game_surf, (sx, sy))

        self.draw_ui(screen)
        if self.state in ('win', 'lose'):
            self.draw_end_screen(screen)

    def draw_menu_screen(self):
        for y in range(H):
            t = y / H
            color = (int(24 + 40 * t), int(18 + 20 * t), int(38 + 25 * t))
            pygame.draw.line(screen, color, (0, y), (W, y))
        for i in range(35):
            x = (i * 83) % W
            y = (i * 47) % H
            pygame.draw.circle(screen, (90, 80, 110), (x, y), 2)

        title = font_big.render('REMSHOCK', True, (255, 220, 130))
        screen.blit(title, (W // 2 - title.get_width() // 2, 65))
        subtitle = font_med.render('BOSS & RUN & GUN', True, (220, 220, 230))
        screen.blit(subtitle, (W // 2 - subtitle.get_width() // 2, 145))

        if self.state == 'menu':
            labels = [
                ('play', 'БОСС'),
                ('run_gun', 'RUN & GUN'),
                ('authors', 'АВТОРЫ'),
                ('exit', 'ВЫХОД'),
            ]
            mouse_pos = pygame.mouse.get_pos()
            for key, label in labels:
                rect = self.menu_buttons[key]
                hovered = rect.collidepoint(mouse_pos)
                fill = (190, 135, 55) if hovered else (115, 75, 45)
                pygame.draw.rect(screen, (20, 15, 20), rect.inflate(6, 6), border_radius=12)
                pygame.draw.rect(screen, fill, rect, border_radius=10)
                pygame.draw.rect(screen, (255, 225, 160), rect, 3, border_radius=10)
                text_surf = font_med.render(label, True, (255, 255, 255))
                screen.blit(text_surf, (rect.centerx - text_surf.get_width() // 2,
                                        rect.centery - text_surf.get_height() // 2))
            hint = font_small.render('Нажми на кнопку, чтобы продолжить', True, (180, 180, 190))
            screen.blit(hint, (W // 2 - hint.get_width() // 2, H - 35))
        else:
            heading = font_big.render('АВТОРЫ', True, (255, 220, 130))
            screen.blit(heading, (W // 2 - heading.get_width() // 2, 185))

            names = ['Разработчики Remshock', 'Валерий Жаков', 'Михаил Вэй', 'Дима Южаков']
            for i, name in enumerate(names):
                txt = font_med.render(name, True, (255, 255, 255))
                screen.blit(txt, (W // 2 - txt.get_width() // 2, 270 + i * 45))
            back_rect = pygame.Rect(30, H - 90, 180, 52)
            pygame.draw.rect(screen, (115, 75, 45), back_rect, border_radius=10)
            pygame.draw.rect(screen, (255, 225, 160), back_rect, 3, border_radius=10)
            back_txt = font_med.render('НАЗАД', True, (255, 255, 255))
            screen.blit(back_txt, (back_rect.centerx - back_txt.get_width() // 2,
                                   back_rect.centery - back_txt.get_height() // 2))
            hint = font_small.render('Также можно нажать ESC', True, (180, 180, 190))
            screen.blit(hint, (W // 2 - hint.get_width() // 2, H - 35))

    def draw_background(self, surf, cam_x=0):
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

        anim_t = self.boss.anim_t if self.state == 'boss' else self.player.anim_t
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
            if self.bullet_right and self.bullet_left:
                img = self.bullet_right if b.vx >= 0 else self.bullet_left
                surf.blit(img, img.get_rect(center=(sx, sy)))
            else:
                pygame.draw.circle(surf, (0, 0, 0), (sx, sy), b.r)

        if self.state == 'boss':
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

        if self.state == 'boss':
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

            label = font_small.render("THE VISCOUS", True, (255, 255, 255))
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
