import os
import pygame


class AssetManager:
    """Единый загрузчик и кэш картинок/спрайт-листов для игры."""

    def __init__(self):
        self._image_cache = {}
        self._custom_cache = {}

    def clear(self):
        self._image_cache.clear()
        self._custom_cache.clear()

    def load_image(self, path, convert_alpha=True):
        """Загружает картинку по пути с кэшированием; возвращает None при ошибке."""
        key = (path, bool(convert_alpha))
        if key in self._image_cache:
            return self._image_cache[key]

        if not path or not os.path.isfile(path):
            self._image_cache[key] = None
            return None

        try:
            img = pygame.image.load(path)
            if convert_alpha and pygame.display.get_surface() is not None:
                img = img.convert_alpha()
        except pygame.error:
            img = None

        self._image_cache[key] = img
        return img

    def get_sprite(self, path, size, fallback_color=(120, 120, 120)):
        """Возвращает спрайт нужного размера или аккуратную заглушку."""
        w, h = int(size[0]), int(size[1])
        cache_key = ("sprite", path, w, h, fallback_color)
        if cache_key in self._custom_cache:
            return self._custom_cache[cache_key]

        raw = self.load_image(path, convert_alpha=True)
        if raw is not None:
            try:
                scaled = pygame.transform.scale(raw, (w, h))
                self._custom_cache[cache_key] = scaled
                return scaled
            except pygame.error:
                pass

        fallback = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(fallback, (*fallback_color, 170), (0, 0, w, h), border_radius=8)
        pygame.draw.rect(fallback, (0, 0, 0, 220), (0, 0, w, h), 3, border_radius=8)
        self._custom_cache[cache_key] = fallback
        return fallback

    def get_subsurface(self, path, rect, scale=1.0, rotate=0.0, flip_x=False, flip_y=False):
        """Вырезает кадр/регион из спрайт-листа, масштабирует, поворачивает и отражает."""
        r = pygame.Rect(rect)
        cache_key = ("sub", path, r.x, r.y, r.w, r.h, scale, rotate, flip_x, flip_y)
        if cache_key in self._custom_cache:
            return self._custom_cache[cache_key]

        sheet = self.load_image(path, convert_alpha=True)
        if sheet is None:
            self._custom_cache[cache_key] = None
            return None

        try:
            img = sheet.subsurface(r).copy()
            if rotate:
                img = pygame.transform.rotate(img, rotate)
            if scale != 1.0:
                img = pygame.transform.scale_by(img, scale)
            if flip_x or flip_y:
                img = pygame.transform.flip(img, flip_x, flip_y)
            self._custom_cache[cache_key] = img
            return img
        except (pygame.error, ValueError):
            self._custom_cache[cache_key] = None
            return None

    def get_ground_tile(self, path, target_h):
        """Вырезает полосу земли с травой из тайлсета без размытия пикселей."""
        target_h = int(target_h)
        cache_key = ("ground_tile", path, target_h)
        if cache_key in self._custom_cache:
            return self._custom_cache[cache_key]

        sheet = self.load_image(path, convert_alpha=True)
        if sheet is not None:
            try:
                sw, sh = sheet.get_size()
                strip_w = max(16, int(sw * 0.25))
                strip_h = max(16, int(sh * 0.22))
                strip_x = 6
                strip_y = max(0, sh - strip_h)

                tile = sheet.subsurface((strip_x, strip_y, strip_w, strip_h)).copy()
                scale_factor = max(1, round(target_h / max(1, tile.get_height())))
                scaled = pygame.transform.scale(
                    tile,
                    (tile.get_width() * scale_factor, tile.get_height() * scale_factor),
                )
                self._custom_cache[cache_key] = scaled
                return scaled
            except pygame.error:
                pass

        fallback = pygame.Surface((64, target_h), pygame.SRCALPHA)
        fallback.fill((90, 58, 32))
        pygame.draw.rect(fallback, (46, 204, 113), (0, 0, 64, max(8, target_h // 4)))
        self._custom_cache[cache_key] = fallback
        return fallback


# Единый экземпляр загрузчика для всего проекта
assets = AssetManager()
