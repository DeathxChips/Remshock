import json
import os
import pygame

CONTROLS_FILE = "controls_config.json"

DEFAULT_BINDINGS = {
    "move_left": pygame.K_a,
    "move_right": pygame.K_d,
    "jump": pygame.K_w,
    "crouch": pygame.K_s,
    "fire_horiz": pygame.K_x,
    "fire_up_diag": pygame.K_q,
    "dash": pygame.K_LSHIFT,
}

ACTION_LABELS = [
    ("move_left", "Влево"),
    ("move_right", "Вправо"),
    ("jump", "Прыжок (вверх)"),
    ("crouch", "Вниз / присед"),
    ("fire_horiz", "Стрельба по горизонтали"),
    ("fire_up_diag", "Стрельба вверх / диагональ"),
    ("dash", "Дэш"),
]

RESERVED_KEYS = {
    pygame.K_ESCAPE,
    pygame.K_r,
    pygame.K_RETURN,
    pygame.K_KP_ENTER,
    pygame.K_BACKSPACE,
    pygame.K_DELETE,
}


def key_to_label(key_code):
    if key_code is None:
        return "---"
    name = pygame.key.name(int(key_code))
    if not name:
        return f"KEY_{key_code}"
    return name.upper()


class ControlSettings:
    """Хранит привязки клавиш и сохраняет/загружает их в JSON-файл."""

    def __init__(self, filepath=CONTROLS_FILE):
        self.filepath = filepath
        self.bindings = dict(DEFAULT_BINDINGS)
        self.load()

    def load(self):
        self.bindings = dict(DEFAULT_BINDINGS)
        if not self.filepath or not os.path.isfile(self.filepath):
            return False
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return False
            raw_bindings = data.get("bindings", data)
            if not isinstance(raw_bindings, dict):
                return False
            for action, default_key in DEFAULT_BINDINGS.items():
                val = raw_bindings.get(action)
                if isinstance(val, int) and val > 0:
                    self.bindings[action] = val
                elif isinstance(val, str) and val.strip():
                    parsed = pygame.key.key_code(val.strip().lower())
                    self.bindings[action] = parsed
                else:
                    self.bindings[action] = default_key
            return True
        except (OSError, ValueError, TypeError, pygame.error):
            self.bindings = dict(DEFAULT_BINDINGS)
            return False

    def save(self):
        payload = {
            "bindings": {
                action: int(key_code)
                for action, key_code in self.bindings.items()
            },
            "key_names": {
                action: key_to_label(key_code)
                for action, key_code in self.bindings.items()
            },
        }
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def set_binding(self, action, new_key):
        if action not in DEFAULT_BINDINGS or new_key is None or new_key in RESERVED_KEYS:
            return False
        old_key = self.bindings.get(action)
        if old_key == new_key:
            return True
        for other_action, bound_key in list(self.bindings.items()):
            if other_action != action and bound_key == new_key:
                self.bindings[other_action] = old_key
        self.bindings[action] = int(new_key)
        return self.save()

    def reset_defaults(self):
        self.bindings = dict(DEFAULT_BINDINGS)
        return self.save()

    def get(self, action):
        return self.bindings.get(action, DEFAULT_BINDINGS.get(action))

    def is_pressed(self, keys, action):
        code = self.get(action)
        if code is None or code < 0 or code >= len(keys):
            return False
        if bool(keys[code]):
            return True
        if code in (pygame.K_LSHIFT, pygame.K_RSHIFT):
            return bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
        return False
