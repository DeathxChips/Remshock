import math
import random
import pygame
from shared import W, H, GROUND_Y, Bullet, Particle


class Enemy:
    def __init__(self, x, y, patrol_min, patrol_max, vx=-2.2, hp=3):
        self.x = float(x)
        self.y = float(y)
        self.w = 44
        self.h = 52
        self.patrol_min = patrol_min
        self.patrol_max = patrol_max
        self.vx = vx
        self.hp = hp
        self.shoot_timer = random.randint(50, 110)

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.w, self.h)


class MovingPlatform:
    def __init__(self, x, y, w, h, move_x=0, move_y=0, speed=0.04):
        self.base_x = float(x)
        self.base_y = float(y)
        self.x = float(x)
        self.y = float(y)
        self.prev_x = float(x)
        self.prev_y = float(y)
        self.w = w
        self.h = h
        self.move_x = move_x
        self.move_y = move_y
        self.speed = speed
        self.t = random.uniform(0, math.pi * 2)

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.w, self.h)

    @property
    def dx(self):
        return self.x - self.prev_x

    def update(self):
        self.prev_x = self.x
        self.prev_y = self.y
        self.t += self.speed
        self.x = self.base_x + math.sin(self.t) * self.move_x
        self.y = self.base_y + math.sin(self.t) * self.move_y


class SpikeHazard:
    def __init__(self, x, y, w, h=22):
        self.rect = pygame.Rect(int(x), int(y), int(w), int(h))


class RunAndGunLevel:
    """
    Уровень «Разлом над бездной» (4 экрана в длину):
    - Земля разделена на островки с пропастями между ними.
    - Падение в пропасть наносит 1 урон и возвращает игрока на последний безопасный островок.
    - Над пропастями есть движущиеся платформы, высокие уступы и шипы.
    """

    def __init__(self, screens=4):
        self.screens = screens
        self.level_width = W * screens
        self.camera_x = 0.0

        # Участки твёрдой земли (x_start, x_end) — между ними пропасти!
        self.ground_segments = [
            (0, 620),                  # 1-й островок
            (810, 1380),               # 2-й островок (пропасть 190 px)
            (1630, 2120),              # 3-й островок (пропасть 250 px)
            (2480, 2980),              # 4-й островок (пропасть 360 px)
            (3220, self.level_width),  # 5-й финальный берег (пропасть 240 px)
        ]

        # Статичные платформы
        self.platforms = [
            pygame.Rect(340, GROUND_Y - 110, 170, 20),
            pygame.Rect(630, GROUND_Y - 145, 140, 20),
            pygame.Rect(910, GROUND_Y - 115, 180, 20),
            pygame.Rect(1130, GROUND_Y - 195, 190, 20),
            pygame.Rect(1720, GROUND_Y - 110, 160, 20),
            pygame.Rect(1930, GROUND_Y - 185, 170, 20),
            pygame.Rect(2560, GROUND_Y - 120, 180, 20),
            pygame.Rect(2790, GROUND_Y - 185, 160, 20),
            pygame.Rect(3340, GROUND_Y - 120, 200, 20),
        ]

        # Шипы на земле
        self.spikes = [
            SpikeHazard(1030, GROUND_Y - 22, 130),
            SpikeHazard(2670, GROUND_Y - 22, 150),
        ]

        self.moving_platforms = []

        # Точки безопасного возрождения при падении в пропасть
        self.checkpoints = [
            (120.0, float(GROUND_Y - 68)),
            (860.0, float(GROUND_Y - 68)),
            (1680.0, float(GROUND_Y - 68)),
            (2520.0, float(GROUND_Y - 68)),
            (3260.0, float(GROUND_Y - 68)),
        ]
        self.respawn_point = self.checkpoints[0]

        self.goal_rect = pygame.Rect(self.level_width - 120, GROUND_Y - 100, 48, 100)

        self.enemies = []
        self.enemy_bullets = []
        self.reset()

    def reset(self):
        self.camera_x = 0.0
        self.respawn_point = self.checkpoints[0]

        self.moving_platforms = [
            MovingPlatform(1430, GROUND_Y - 120, 130, 20, move_x=55, move_y=0, speed=0.045),
            MovingPlatform(2160, GROUND_Y - 135, 120, 20, move_x=0, move_y=45, speed=0.05),
            MovingPlatform(2320, GROUND_Y - 110, 120, 20, move_x=50, move_y=0, speed=0.045),
            MovingPlatform(3030, GROUND_Y - 130, 130, 20, move_x=45, move_y=-30, speed=0.05),
        ]

        self.enemies = [
            Enemy(450, GROUND_Y - 52, 330, 580, vx=-2.0, hp=3),
            Enemy(1150, GROUND_Y - 247, 1130, 1310, vx=-1.6, hp=3),
            Enemy(1220, GROUND_Y - 52, 1180, 1360, vx=-2.2, hp=3),
            Enemy(1850, GROUND_Y - 52, 1660, 2090, vx=-2.5, hp=4),
            Enemy(2560, GROUND_Y - 52, 2500, 2650, vx=-1.8, hp=4),
            Enemy(2860, GROUND_Y - 52, 2830, 2960, vx=-2.2, hp=4),
            Enemy(3420, GROUND_Y - 172, 3340, 3530, vx=-2.0, hp=5),
        ]
        self.enemy_bullets.clear()

    def is_over_ground(self, x_left, x_right):
        """Есть ли под ногами игрока твёрдый участок земли."""
        foot_left = x_left + 10
        foot_right = x_right - 10
        for seg_start, seg_end in self.ground_segments:
            if foot_right >= seg_start and foot_left <= seg_end:
                return True
        return False

    def respawn_from_pit(self, p, game):
        p.hit(game)
        if not p.alive:
            return
        rx, ry = self.respawn_point
        p.x = rx
        p.y = ry
        p.vx = 0.0
        p.vy = 0.0
        p.on_ground = True
        for _ in range(14):
            game.particles.append(
                Particle(
                    p.x + p.w / 2,
                    p.y + p.h / 2,
                    random.uniform(-4, 4),
                    random.uniform(-5, 1),
                    (120, 200, 255),
                    24,
                )
            )

    def update(self, keys, game):
        p = game.player
        p.x = max(0.0, min(self.level_width - p.w, p.x))

        # Обновляем чекпоинт по мере продвижения вправо
        for cp_x, cp_y in self.checkpoints:
            if p.x >= cp_x:
                self.respawn_point = (cp_x, cp_y)

        # Обновляем движущиеся платформы
        for mp in self.moving_platforms:
            mp.update()

        # Если упал ниже экрана в пропасть — урон и возврат на островок
        if p.y > H + 20:
            self.respawn_from_pit(p, game)
            return

        # Коллизия со статичными и движущимися платформами при падении
        prev_bottom = p.y + p.h - p.vy
        curr_bottom = p.y + p.h
        player_rect = pygame.Rect(int(p.x), int(p.y), p.w, p.h)

        if p.vy >= 0:
            for plat in self.platforms:
                if (
                    player_rect.right > plat.left + 6
                    and player_rect.left < plat.right - 6
                    and prev_bottom <= plat.top + 10
                    and curr_bottom >= plat.top
                ):
                    p.y = float(plat.top - p.h)
                    p.vy = 0.0
                    p.on_ground = True
                    break

            for mp in self.moving_platforms:
                r = mp.rect
                if (
                    player_rect.right > r.left + 6
                    and player_rect.left < r.right - 6
                    and prev_bottom <= r.top + 12
                    and curr_bottom >= r.top
                ):
                    p.y = float(r.top - p.h)
                    p.x += mp.dx
                    p.vy = 0.0
                    p.on_ground = True
                    break

        # Опасность: шипы
        player_rect = pygame.Rect(int(p.x), int(p.y), p.w, p.h)
        if p.invuln == 0:
            for spike in self.spikes:
                if player_rect.colliderect(spike.rect):
                    p.hit(game)
                    p.vy = -11
                    break

        # Попадания пуль игрока по врагам уровня
        remaining_bullets = []
        for b in game.bullets:
            hit_enemy = False
            for enemy in self.enemies:
                if enemy.rect.collidepoint(b.x, b.y):
                    enemy.hp -= 1
                    hit_enemy = True
                    for _ in range(5):
                        game.particles.append(
                            Particle(
                                b.x,
                                b.y,
                                random.uniform(-3, 3),
                                random.uniform(-3, 1),
                                (255, 200, 60),
                                18,
                            )
                        )
                    break
            if not hit_enemy:
                remaining_bullets.append(b)
        game.bullets = remaining_bullets

        # Обновление врагов и стрельба
        alive_enemies = []
        for enemy in self.enemies:
            if enemy.hp <= 0:
                for _ in range(10):
                    game.particles.append(
                        Particle(
                            enemy.x + enemy.w / 2,
                            enemy.y + enemy.h / 2,
                            random.uniform(-4, 4),
                            random.uniform(-5, 1),
                            (255, 90, 90),
                            24,
                        )
                    )
                continue

            enemy.x += enemy.vx
            if enemy.x < enemy.patrol_min:
                enemy.x = enemy.patrol_min
                enemy.vx = abs(enemy.vx)
            elif enemy.x + enemy.w > enemy.patrol_max:
                enemy.x = enemy.patrol_max - enemy.w
                enemy.vx = -abs(enemy.vx)

            on_screen = (
                enemy.x + enemy.w >= self.camera_x - 80
                and enemy.x <= self.camera_x + W + 80
            )
            if on_screen:
                enemy.shoot_timer -= 1
                if enemy.shoot_timer <= 0:
                    enemy.shoot_timer = 105
                    direction = -1 if enemy.x > p.x else 1
                    self.enemy_bullets.append(
                        Bullet(
                            enemy.x + enemy.w / 2,
                            enemy.y + enemy.h / 2,
                            direction * 6.5,
                            0,
                            8,
                            life=180,
                        )
                    )

            if p.invuln == 0 and enemy.rect.colliderect(pygame.Rect(int(p.x), int(p.y), p.w, p.h)):
                p.hit(game)

            alive_enemies.append(enemy)
        self.enemies = alive_enemies

        # Пули врагов по игроку
        alive_eb = []
        for eb in self.enemy_bullets:
            eb.x += eb.vx
            eb.y += eb.vy
            eb.life -= 1
            if (
                eb.life <= 0
                or eb.x < self.camera_x - 100
                or eb.x > self.camera_x + W + 100
            ):
                continue
            if (
                p.invuln == 0
                and pygame.Rect(int(p.x), int(p.y), p.w, p.h).collidepoint(eb.x, eb.y)
            ):
                p.hit(game)
                continue
            alive_eb.append(eb)
        self.enemy_bullets = alive_eb

        # Плавное следование камеры за игроком
        target_cam_x = p.x + p.w / 2 - W * 0.35
        max_cam_x = max(0.0, self.level_width - W)
        target_cam_x = max(0.0, min(max_cam_x, target_cam_x))
        self.camera_x += (target_cam_x - self.camera_x) * 0.15

        # Обновляем анимацию ходьбы уже после проверки всех платформ
        p.sync_walk_animation()

        # Достижение выхода с уровня
        if pygame.Rect(int(p.x), int(p.y), p.w, p.h).colliderect(self.goal_rect):
            game.on_run_and_gun_complete()

    def draw_ground(self, surf, ground_tile, cam_x):
        """Отрисовывает островки земли с пропастями между ними."""
        tile_w = ground_tile.get_width()

        # Тёмная бездна внизу пропастей
        for i in range(len(self.ground_segments) - 1):
            pit_start = self.ground_segments[i][1] - int(cam_x)
            pit_end = self.ground_segments[i + 1][0] - int(cam_x)
            pit_w = pit_end - pit_start
            if pit_w > 0 and pit_end >= 0 and pit_start <= W:
                abyss = pygame.Surface((pit_w, H - GROUND_Y), pygame.SRCALPHA)
                abyss.fill((12, 8, 22, 210))
                surf.blit(abyss, (pit_start, GROUND_Y))

        # Островки твёрдой земли
        for seg_start, seg_end in self.ground_segments:
            vis_start = max(seg_start, int(cam_x) - tile_w)
            vis_end = min(seg_end, int(cam_x) + W + tile_w)
            if vis_end <= seg_start or vis_start >= seg_end:
                continue

            seg_w = seg_end - seg_start
            draw_x = seg_start - int(cam_x)
            for local_x in range(0, seg_w, tile_w):
                sx = draw_x + local_x
                if sx > W or sx + tile_w < 0:
                    continue
                rem_w = min(tile_w, seg_w - local_x)
                if rem_w < tile_w:
                    sub = ground_tile.subsurface((0, 0, rem_w, ground_tile.get_height()))
                    surf.blit(sub, (sx, GROUND_Y))
                else:
                    surf.blit(ground_tile, (sx, GROUND_Y))

            left_s = seg_start - int(cam_x)
            right_s = seg_end - int(cam_x)
            pygame.draw.line(surf, (0, 0, 0), (left_s, GROUND_Y), (right_s, GROUND_Y), 3)
            if seg_start > 0:
                pygame.draw.line(surf, (0, 0, 0), (left_s, GROUND_Y), (left_s, H), 3)
            if seg_end < self.level_width:
                pygame.draw.line(surf, (0, 0, 0), (right_s, GROUND_Y), (right_s, H), 3)

    def draw(self, surf):
        cam = int(self.camera_x)

        for plat in self.platforms:
            screen_plat = plat.move(-cam, 0)
            if screen_plat.right < -20 or screen_plat.left > W + 20:
                continue
            pygame.draw.rect(surf, (110, 72, 42), screen_plat, border_radius=4)
            pygame.draw.rect(
                surf,
                (60, 210, 120),
                (screen_plat.x, screen_plat.y, screen_plat.w, 6),
                border_radius=3,
            )

        for mp in self.moving_platforms:
            r = mp.rect.move(-cam, 0)
            if r.right < -20 or r.left > W + 20:
                continue
            pygame.draw.rect(surf, (65, 105, 165), r, border_radius=5)
            pygame.draw.rect(surf, (255, 215, 90), (r.x, r.y, r.w, 5), border_radius=3)
            pygame.draw.rect(surf, (0, 0, 0), r, 2, border_radius=5)

        for spike in self.spikes:
            r = spike.rect.move(-cam, 0)
            if r.right < -20 or r.left > W + 20:
                continue
            step = 18
            for sx in range(r.left, r.right - 6, step):
                pts = [
                    (sx, r.bottom),
                    (sx + step // 2, r.top),
                    (min(r.right, sx + step), r.bottom),
                ]
                pygame.draw.polygon(surf, (215, 220, 230), pts)
                pygame.draw.polygon(surf, (20, 20, 25), pts, 2)

        screen_goal = self.goal_rect.move(-cam, 0)
        pygame.draw.rect(surf, (255, 215, 0), screen_goal, border_radius=6)
        pygame.draw.rect(surf, (0, 0, 0), screen_goal, 3, border_radius=6)

        for enemy in self.enemies:
            r = enemy.rect.move(-cam, 0)
            if r.right < -40 or r.left > W + 40:
                continue
            pygame.draw.rect(surf, (210, 65, 85), r, border_radius=6)
            pygame.draw.rect(surf, (0, 0, 0), r, 2, border_radius=6)

        for eb in self.enemy_bullets:
            sx = int(eb.x - cam)
            sy = int(eb.y)
            if -30 <= sx <= W + 30:
                pygame.draw.circle(surf, (255, 110, 40), (sx, sy), eb.r)
                pygame.draw.circle(surf, (0, 0, 0), (sx, sy), eb.r, 2)
