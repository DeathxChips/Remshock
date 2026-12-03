import random
import pygame
from shared import W, H, GROUND_Y, Bullet, Particle


class Enemy:
    def __init__(self, x, y, vx=-2.2, hp=3):
        self.x = float(x)
        self.y = float(y)
        self.w = 44
        self.h = 52
        self.vx = vx
        self.hp = hp
        self.shoot_timer = random.randint(60, 120)

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y), self.w, self.h)


class RunAndGunLevel:
    def __init__(self):
        # Платформы: (x, y, ширина, высота)
        self.platforms = [
            pygame.Rect(180, GROUND_Y - 100, 180, 20),
            pygame.Rect(450, GROUND_Y - 180, 200, 20),
            pygame.Rect(710, GROUND_Y - 110, 170, 20),
        ]
        self.goal_rect = pygame.Rect(W - 80, GROUND_Y - 90, 40, 90)
        self.enemies = []
        self.enemy_bullets = []
        self.reset()

    def reset(self):
        self.enemies = [
            Enemy(520, GROUND_Y - 52, vx=-2.0, hp=3),
            Enemy(760, GROUND_Y - 162, vx=-1.5, hp=4),
        ]
        self.enemy_bullets.clear()

    def update(self, keys, game):
        p = game.player

        # Вертикальная коллизия с односторонними платформами при падении
        prev_bottom = p.y + p.h - p.vy
        curr_bottom = p.y + p.h
        player_rect = pygame.Rect(int(p.x), int(p.y), p.w, p.h)

        if p.vy >= 0:
            for plat in self.platforms:
                if (
                    player_rect.right > plat.left + 6
                    and player_rect.left < plat.right - 6
                    and prev_bottom <= plat.top + 8
                    and curr_bottom >= plat.top
                ):
                    p.y = plat.top - p.h
                    p.vy = 0
                    p.on_ground = True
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

        # Обновление врагов и их выстрелов
        alive_enemies = []
        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue
            enemy.x += enemy.vx
            if enemy.x < 220 or enemy.x + enemy.w > W - 100:
                enemy.vx *= -1

            enemy.shoot_timer -= 1
            if enemy.shoot_timer <= 0:
                enemy.shoot_timer = 110
                direction = -1 if enemy.x > p.x else 1
                self.enemy_bullets.append(
                    Bullet(
                        enemy.x + enemy.w / 2,
                        enemy.y + enemy.h / 2,
                        direction * 6.5,
                        0,
                        8,
                        life=160,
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
            if eb.life <= 0 or eb.x < -30 or eb.x > W + 30:
                continue
            if p.invuln == 0 and pygame.Rect(int(p.x), int(p.y), p.w, p.h).collidepoint(eb.x, eb.y):
                p.hit(game)
                continue
            alive_eb.append(eb)
        self.enemy_bullets = alive_eb

        # Достижение выхода с уровня
        if pygame.Rect(int(p.x), int(p.y), p.w, p.h).colliderect(self.goal_rect):
            game.on_run_and_gun_complete()

    def draw(self, surf):
        for plat in self.platforms:
            pygame.draw.rect(surf, (110, 72, 42), plat, border_radius=4)
            pygame.draw.rect(surf, (60, 210, 120), (plat.x, plat.y, plat.w, 6), border_radius=3)

        pygame.draw.rect(surf, (255, 215, 0), self.goal_rect, border_radius=6)

        for enemy in self.enemies:
            pygame.draw.rect(surf, (210, 65, 85), enemy.rect, border_radius=6)

        for eb in self.enemy_bullets:
            pygame.draw.circle(surf, (255, 110, 40), (int(eb.x), int(eb.y)), eb.r)