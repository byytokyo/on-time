"""
on-time — arte ASCII compacta com campo de entrada.

Uso como script:
    python on_time.py

Uso como módulo:
    from on_time import OnTime

    texto = OnTime().run()        # retorna o que o usuário digitou
    print(texto)
    print(OnTime().usuario_input) # mesmo valor, guardado no atributo

Controles:
    Digitar      escreve no campo
    Backspace    apaga o último caractere
    Enter        confirma a entrada e encerra
    Ctrl+C       sai sem confirmar

Requisitos:
    pip install rich
"""

from __future__ import annotations

import codecs
import math
import os
import queue
import sys
import threading
import time
from datetime import datetime

from rich.align import Align
from rich.console import Console, Group, RenderableType
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

Cell = tuple[str, str]


class OnTime:
    """Arte ASCII compacta com relógio, hora digital, título e campo de entrada."""

    # Fonte de 3 linhas para os dígitos e o separador de horas
    DIGITS: dict[str, list[str]] = {
        "0": [" _ ", "| |", "|_|"],
        "1": ["   ", "  |", "  |"],
        "2": [" _ ", " _|", "|_ "],
        "3": [" _ ", " _|", " _|"],
        "4": ["   ", "|_|", "  |"],
        "5": [" _ ", "|_ ", " _|"],
        "6": [" _ ", "|_ ", "|_|"],
        "7": [" _ ", "  |", "  |"],
        "8": [" _ ", "|_|", "|_|"],
        "9": [" _ ", "|_|", " _|"],
        ":": ["   ", " . ", " . "],
    }

    # Fonte de 3 linhas para o título
    TITLE_FONT: dict[str, list[str]] = {
        "O": [" _ ", "| |", "|_|"],
        "N": ["|\\ |", "| \\|", "|  |"],
        "-": ["   ", "---", "   "],
        "T": ["___", " | ", " | "],
        "I": ["___", " | ", "_|_"],
        "M": ["|\\/|", "|  |", "|  |"],
        "E": ["___", "|_ ", "|_ "],
    }

    TITLE = "ON-TIME"
    TITLE_STYLES = [
        "bold bright_cyan",
        "bold bright_cyan",
        "bold bright_blue",
        "bold bright_blue",
        "bold bright_magenta",
        "bold bright_magenta",
        "bold bright_magenta",
    ]

    TAGLINE = "pontualidade em cada segundo"
    PROMPT = "> "
    PLACEHOLDER = "digite e pressione Enter"

    # Largura comum dos painéis (arte e campo de entrada)
    WIDTH = 56

    # Grade do mini relógio analógico
    CLOCK_W, CLOCK_H = 15, 7
    CLOCK_CX, CLOCK_CY = 7, 3
    CLOCK_RX, CLOCK_RY = 6, 3  # proporção compensa a altura do caractere

    def __init__(self, console: Console | None = None, refresh_seconds: float = 0.1) -> None:
        self.console = console or Console()
        self.refresh_seconds = refresh_seconds
        self.usuario_input: str = ""
        self._done = False

    # ------------------------------------------------------------------
    # Mini relógio analógico
    # ------------------------------------------------------------------
    def _put(self, grid: list[list[Cell]], x: int, y: int, ch: str, style: str) -> None:
        if 0 <= x < self.CLOCK_W and 0 <= y < self.CLOCK_H:
            grid[y][x] = (ch, style)

    def _draw_hand(
        self,
        grid: list[list[Cell]],
        angle_deg: float,
        length: float,
        ch: str,
        style: str,
    ) -> None:
        """Desenha um ponteiro a partir do centro, medido a partir das 12h."""
        a = math.radians(angle_deg)
        steps = int(length * 4)
        for s in range(1, steps + 1):
            t = s / 4
            x = self.CLOCK_CX + round(math.sin(a) * t * 2)
            y = self.CLOCK_CY - round(math.cos(a) * t)
            self._put(grid, x, y, ch, style)

    def build_clock(self, now: datetime | None = None) -> Text:
        now = now or datetime.now()
        grid: list[list[Cell]] = [
            [(" ", "") for _ in range(self.CLOCK_W)] for _ in range(self.CLOCK_H)
        ]

        # Aro
        for i in range(360):
            a = math.radians(i)
            x = self.CLOCK_CX + round(self.CLOCK_RX * math.sin(a))
            y = self.CLOCK_CY - round(self.CLOCK_RY * math.cos(a))
            self._put(grid, x, y, ".", "cyan")

        # Marcadores das horas (quartos em destaque)
        for h in range(12):
            a = math.radians(h * 30)
            x = self.CLOCK_CX + round((self.CLOCK_RX - 1) * math.sin(a))
            y = self.CLOCK_CY - round((self.CLOCK_RY - 1) * math.cos(a))
            if h % 3 == 0:
                self._put(grid, x, y, "O", "bold yellow")
            else:
                self._put(grid, x, y, "o", "bold bright_white")

        # Ponteiros
        second = now.second
        minute_angle = (now.minute + second / 60) * 6
        hour_angle = ((now.hour % 12) + now.minute / 60) * 30

        self._draw_hand(grid, hour_angle, 2, "#", "bold bright_white")
        self._draw_hand(grid, minute_angle, 3.5, "=", "bold bright_cyan")
        self._draw_hand(grid, second * 6, 4, ".", "bold red")
        self._put(grid, self.CLOCK_CX, self.CLOCK_CY, "@", "bold yellow")

        text = Text()
        for idx, row in enumerate(grid):
            for ch, style in row:
                text.append(ch, style=style)
            if idx < self.CLOCK_H - 1:
                text.append("\n")
        return text

    # ------------------------------------------------------------------
    # Glifos de 3 linhas
    # ------------------------------------------------------------------
    @staticmethod
    def _glyph_width(glyph: list[str]) -> int:
        return max(len(row) for row in glyph)

    def _render_glyphs(
        self,
        chars: str,
        font: dict[str, list[str]],
        styles: list[str],
    ) -> Text:
        text = Text()
        for row in range(3):
            for i, ch in enumerate(chars):
                glyph = font[ch]
                width = self._glyph_width(glyph)
                text.append(glyph[row].ljust(width) + " ", style=styles[i])
            if row < 2:
                text.append("\n")
        return text

    def build_digital_time(self, now: datetime | None = None) -> Text:
        now = now or datetime.now()
        chars = now.strftime("%H:%M:%S")
        styles = ["bold yellow" if c == ":" else "bold bright_cyan" for c in chars]
        return self._render_glyphs(chars, self.DIGITS, styles)

    def build_title(self) -> Text:
        return self._render_glyphs(self.TITLE, self.TITLE_FONT, self.TITLE_STYLES)

    # ------------------------------------------------------------------
    # Campo de entrada
    # ------------------------------------------------------------------
    def build_input_panel(self) -> Panel:
        if self.usuario_input:
            content = Text.assemble(
                (self.PROMPT, "bold cyan"),
                (self.usuario_input, "bold white"),
                ("_", "blink cyan"),
            )
        else:
            content = Text.assemble(
                (self.PROMPT, "bold cyan"),
                ("_", "blink cyan"),
                (f"  {self.PLACEHOLDER}", "dim"),
            )

        return Panel(
            content,
            title="usuario_input",
            title_align="left",
            subtitle="Enter confirma · Ctrl+C sai",
            subtitle_align="right",
            border_style="cyan",
            padding=(0, 1),
            width=self.WIDTH,
        )

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def build_screen(self) -> RenderableType:
        now = datetime.now()

        top = Table.grid(padding=(0, 3))
        top.add_column()
        top.add_column()
        top.add_row(
            self.build_clock(now),
            Align(self.build_digital_time(now), vertical="middle", height=self.CLOCK_H),
        )

        art_body = Group(
            top,
            Text(""),
            Align.center(self.build_title()),
            Text(""),
            Text(self.TAGLINE, style="italic white", justify="center"),
            Text(now.strftime("%d/%m/%Y"), style="dim", justify="center"),
        )

        art_panel = Panel(
            Align.center(art_body),
            border_style="cyan",
            padding=(0, 2),
            width=self.WIDTH,
        )

        stack = Group(art_panel, self.build_input_panel())

        return Align(
            stack,
            align="center",
            vertical="middle",
            height=self.console.size.height,
        )

    # ------------------------------------------------------------------
    # Entrada de teclado
    # ------------------------------------------------------------------
    @staticmethod
    def _normalize(ch: str) -> str | None:
        if ch in ("\r", "\n"):
            return "ENTER"
        if ch in ("\x08", "\x7f"):
            return "BACKSPACE"
        if ch == "\x03":
            return "CTRL_C"
        if ch.isprintable():
            return ch
        return None

    def _emit(self, ch: str, put) -> None:
        key = self._normalize(ch)
        if key is not None:
            put(key)

    def _read_keys_posix(self, put) -> None:
        import select

        decoder = codecs.getincrementaldecoder("utf-8")()
        fd = sys.stdin.fileno()
        while True:
            data = os.read(fd, 1)
            if not data:
                return
            ch = decoder.decode(data)
            if not ch:
                continue
            if ch == "\x1b":
                # Descarta sequências de escape (setas, F-keys etc.)
                while select.select([fd], [], [], 0.01)[0]:
                    os.read(fd, 1)
                continue
            self._emit(ch, put)

    def _read_keys_windows(self, put) -> None:
        import msvcrt

        while True:
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                msvcrt.getwch()  # descarta a segunda parte da tecla especial
                continue
            self._emit(ch, put)

    def _read_keys(self, put) -> None:
        if sys.platform == "win32":
            self._read_keys_windows(put)
        else:
            self._read_keys_posix(put)

    def _enter_cbreak(self):
        """Ativa modo cbreak no POSIX para ler teclas sem esperar Enter."""
        if sys.platform == "win32" or not sys.stdin.isatty():
            return None
        import termios
        import tty

        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        tty.setcbreak(fd)
        return old

    def _restore_terminal(self, old) -> None:
        # sys.platform (e não os.name) é o que o Pylance entende para descartar
        # o ramo do Windows, onde o módulo termios não tem tcsetattr.
        if old is None or sys.platform == "win32":
            return
        import termios

        termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old)

    def _handle_key(self, key: str) -> None:
        if key == "ENTER":
            self._done = True
        elif key == "BACKSPACE":
            self.usuario_input = self.usuario_input[:-1]
        elif key == "CTRL_C":
            raise KeyboardInterrupt
        else:
            self.usuario_input += key

    # ------------------------------------------------------------------
    # Execução
    # ------------------------------------------------------------------
    def ler_entrada_externa(self) -> str:
        """
        Chama usuario_input de terminal/input/inserir_termi.py e guarda o retorno
        em self.usuario_input. O import é feito aqui (e não no topo do arquivo)
        para que o on_time.py continue funcionando mesmo sem esse módulo.
        """
        try:
            from terminal.input.inserir_termi import usuario_input
        except ImportError as erro:
            raise ImportError(
                "Não encontrei terminal/input/inserir_termi.py. "
                "Rode o script a partir da pasta raiz do projeto, onde existe a pasta 'terminal'."
            ) from erro

        valor = usuario_input()
        self.usuario_input = "" if valor is None else str(valor)
        return self.usuario_input

    def run(self) -> str:
        """
        Mostra a arte em tela cheia com o campo de entrada.
        Retorna o texto digitado quando o usuário pressiona Enter.
        Ctrl+C encerra a execução e retorna o que foi digitado até então.
        """
        self._done = False
        keys: queue.Queue[str] = queue.Queue()
        old_term = self._enter_cbreak()
        reader = threading.Thread(target=self._read_keys, args=(keys.put,), daemon=True)

        try:
            reader.start()
            with Live(console=self.console, screen=True, auto_refresh=False) as live:
                while not self._done:
                    while not self._done:
                        try:
                            key = keys.get_nowait()
                        except queue.Empty:
                            break
                        self._handle_key(key)

                    live.update(self.build_screen(), refresh=True)
                    time.sleep(self.refresh_seconds)
        except KeyboardInterrupt:
            pass
        finally:
            self._restore_terminal(old_term)

        return self.usuario_input


if __name__ == "__main__":
    valor = OnTime().ler_entrada_externa()
    print(f"usuario_input: {valor}")