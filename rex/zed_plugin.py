"""Rex block plugin that shows Zed in a block. See "Plugin de Rex" in rex/README.md.

Each block runs rex/bin/zed-rex in a pseudo-terminal and relays it over the block's terminal
stream. Rex starts it from the rex.plugin entry in rex/zed.lua.

    rex block new dev.local.zed.editor '{"path": "/some/folder"}'
    rex block call -b BLOCK open '{"paths": ["/some/file.rs:10"]}'
    rex block call -b BLOCK action '{"name": "git_graph::Open"}'
    rex block call -b BLOCK path
"""
import base64
import fcntl
import json
import os
import pty
import signal
import socket
import struct
import subprocess
import sys
import termios
import threading
import time
import traceback

HOME = os.path.expanduser("~")
ZED_REX = os.path.join(os.path.dirname(os.path.realpath(__file__)), "bin", "zed-rex")
PROFILE = os.path.join(HOME, ".local/share/zed-rex")
RUN = os.path.join(PROFILE, "run")
REX = os.path.join(
    HOME,
    "Library/Application Support/com.superlogical.rex/RexServer/Versions/Current",
    "Rex Server.app/Contents/MacOS/rex",
)
SHELL = os.environ.get("SHELL") or "/bin/zsh"

INPUT, RESIZE, WATCHED, CONTEXT = 1, 2, 3, 4

os.makedirs(PROFILE, exist_ok=True)
log_file = open(os.path.join(PROFILE, "plugin.log"), "a", buffering=1)
sys.stderr = log_file
log_lock = threading.Lock()


def log(*parts):
    with log_lock:
        log_file.write(time.strftime("%H:%M:%S ") + " ".join(str(part) for part in parts) + "\n")


read_fd, write_fd = (int(fd) for fd in os.environ["REX_PLUGIN_PIPES"].split(","))
send_lock = threading.Lock()
data_endpoint = None
blocks = {}


def send(message):
    line = json.dumps(message, separators=(",", ":")) + "\n"
    with send_lock:
        os.write(write_fd, line.encode())
    if message.get("type") not in ("ack",):
        log("->", line.strip()[:500])


def reply(request, result=None, error=None):
    message = {"type": "reply", "id": request["id"]}
    if result is not None:
        message["result"] = result
    if error is not None:
        message["error"] = {"code": "not_supported", "message": error}
    send(message)


def welcome():
    path_schema = {"type": "string", "description": "A folder or file to open in Zed."}
    return {
        "type": "welcome",
        "api_revision": 69,
        "version": "0.1.0",
        "creators": [{
            "name": "dev.local.zed",
            "title": "Zed",
            "description": "The Zed editor, running in a block.",
            "flavors": [{
                "name": "editor",
                "title": "Zed",
                "description": "Zed with a project folder open.",
                "ui": ["terminal"],
                "options_schema": {
                    "type": "object",
                    "properties": {"path": path_schema},
                    "additionalProperties": False,
                },
            }],
            "api": {"methods": {
                "open": {
                    "description": "Open files in this Zed. A path may end in :LINE or :LINE:COLUMN.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"paths": {"type": "array", "items": {"type": "string"}}},
                        "required": ["paths"],
                        "additionalProperties": False,
                    },
                },
                "action": {
                    "description": "Run a Zed action by name, such as git_graph::Open.",
                    "input_schema": {
                        "type": "object",
                        "properties": {"name": {"type": "string"}},
                        "required": ["name"],
                        "additionalProperties": False,
                    },
                },
                "path": {
                    "description": "Return the folder or file that this Zed was opened with.",
                    "input_schema": {"type": "object", "additionalProperties": False},
                },
            }},
        }],
    }


class Block:
    def __init__(self, block_id, path):
        self.block_id = block_id
        self.path = path
        self.process = None
        self.master = None
        self.stream = None  # (stream_id, socket)
        self.stream_lock = threading.Lock()
        self.size = (80, 24, 0, 0)
        self.closing = False

    def set_size(self, columns, rows, cell_width, cell_height):
        self.size = (columns, rows, cell_width, cell_height)
        if self.master is not None:
            winsize = struct.pack("HHHH", rows, columns, columns * cell_width, rows * cell_height)
            fcntl.ioctl(self.master, termios.TIOCSWINSZ, winsize)

    def start(self, env_entries):
        self.master, slave = pty.openpty()
        self.set_size(*self.size)
        env = dict(os.environ)
        env.update(entry.split("=", 1) for entry in env_entries if "=" in entry)
        env["REX_BLOCK"] = self.block_id

        def controlling_terminal():
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        # A login shell gives Zed the PATH that language servers and its terminal need.
        command = [SHELL, "-l", "-c", 'exec "$0" "$@"', ZED_REX, self.path]
        self.process = subprocess.Popen(
            command, stdin=slave, stdout=slave, stderr=slave, env=env, cwd=self.folder(),
            start_new_session=True, preexec_fn=controlling_terminal, close_fds=True,
        )
        os.close(slave)
        log("started zed", self.process.pid, "for", self.block_id, self.path)
        threading.Thread(target=self.pump_output, daemon=True).start()
        threading.Thread(target=self.wait_for_exit, daemon=True).start()

    def folder(self):
        return self.path if os.path.isdir(self.path) else os.path.dirname(self.path) or HOME

    def pump_output(self):
        while True:
            try:
                chunk = os.read(self.master, 1 << 16)
            except OSError:
                break
            if not chunk:
                break
            with self.stream_lock:
                if self.stream is not None:
                    try:
                        self.stream[1].sendall(chunk)
                    except OSError as error:
                        log("stream write failed", self.block_id, error)

    def wait_for_exit(self):
        code = self.process.wait()
        log("zed exited", code, "for", self.block_id)
        instance = os.path.join(RUN, self.block_id.removeprefix("block:"))
        for leftover in (instance + ".sock", instance + ".root"):
            try:
                os.remove(leftover)
            except FileNotFoundError:
                pass
        if not self.closing:
            # Zed quit by itself, for example with "zed: quit", so the block has nothing left to show.
            subprocess.run([REX, "block", "close", self.block_id], capture_output=True)

    def attach(self, request):
        stream_id = request["stream_id"]
        token = base64.urlsafe_b64decode(request["token"] + "=" * (-len(request["token"]) % 4))
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.connect(data_endpoint)
        connection.sendall(b"\x01" + token)
        size = request.get("size") or {}
        columns, rows = size.get("columns", 80), size.get("rows", 24)
        cell_width, cell_height = size.get("cell_width", 0), size.get("cell_height", 0)
        with self.stream_lock:
            previous, self.stream = self.stream, (stream_id, connection)
        if previous is not None:
            previous[1].close()
        if self.process is None:
            self.size = (columns, rows, cell_width, cell_height)
            self.start(request.get("env") or [])
        else:
            # A new client starts with an empty screen. Changing the size makes Zed draw it all again.
            self.set_size(columns, max(rows - 1, 1), cell_width, cell_height)
            os.killpg(self.process.pid, signal.SIGWINCH)
            time.sleep(0.05)
            self.set_size(columns, rows, cell_width, cell_height)
            os.killpg(self.process.pid, signal.SIGWINCH)
        threading.Thread(target=self.pump_input, args=(stream_id, connection), daemon=True).start()

    def pump_input(self, stream_id, connection):
        reader = connection.makefile("rb")
        while True:
            header = reader.read(5)
            if len(header) < 5:
                break
            kind, length = header[0], struct.unpack(">I", header[1:])[0]
            payload = reader.read(length)
            if kind == INPUT and self.master is not None:
                os.write(self.master, payload)
            elif kind == RESIZE and len(payload) >= 16:
                self.set_size(*struct.unpack(">IIII", payload[:16]))
            elif kind not in (WATCHED, CONTEXT):
                log("unknown frame", kind, payload[:100])
        log("stream", stream_id, "ended for", self.block_id)

    def detach(self, stream_id):
        with self.stream_lock:
            if self.stream is not None and self.stream[0] == stream_id:
                self.stream[1].close()
                self.stream = None

    def control(self, lines):
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.connect(os.path.join(RUN, self.block_id.removeprefix("block:") + ".sock"))
        with connection:
            connection.sendall("".join(line + "\n" for line in lines).encode())

    def close(self):
        self.closing = True
        if self.process is not None and self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGTERM)
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
        self.detach(self.stream[0] if self.stream else None)


def options_of(request):
    options = request.get("options") or {}
    if isinstance(options, str):
        options = json.loads(options)
    return options


def handle(message):
    global data_endpoint
    kind = message.get("type")
    block = blocks.get(message.get("block_id"))
    if kind == "hello":
        data_endpoint = message["data_endpoint"]
        send(welcome())
    elif kind == "block.event":
        send({"type": "ack", "block_id": message["block_id"], "seq": message["seq"]})
    elif kind in ("block.create", "block.restore"):
        options = options_of(message)
        path = options.get("path")
        if kind == "block.restore" and not path and message.get("dir"):
            try:
                with open(os.path.join(message["dir"], "state.json")) as state:
                    path = json.load(state).get("path")
            except OSError as error:
                log("no saved state", error)
        blocks[message["block_id"]] = Block(message["block_id"], os.path.expanduser(path or HOME))
        reply(message)
    elif kind == "terminal.open":
        reply(message)
        block.attach(message)
    elif kind == "data.cancel":
        if block is not None:
            block.detach(message["stream_id"])
        send({"type": "data.closed", "block_id": message["block_id"], "stream_id": message["stream_id"],
              "code": 1, "count": 0, "message": "context canceled", "terminal_result": "failed"})
    elif kind == "block.snapshot":
        if block is not None and message.get("dir"):
            with open(os.path.join(message["dir"], "state.json"), "w") as state:
                json.dump({"path": block.path}, state)
        reply(message)
    elif kind == "block.call":
        args = message.get("args") or {}
        if message["method"] == "open":
            block.control(["open " + path for path in args.get("paths", [])])
            reply(message, {})
        elif message["method"] == "action":
            block.control(["action " + args["name"]])
            reply(message, {})
        elif message["method"] == "path":
            reply(message, {"path": block.path})
        else:
            reply(message, error="no method " + message["method"])
    elif kind == "block.close":
        if block is not None:
            block.close()
            blocks.pop(message["block_id"], None)
        reply(message)
    elif kind == "ping":
        reply(message)
    elif kind == "shutdown":
        # Rex keeps the blocks in their panes and restores them when the plugin runs again.
        for block in list(blocks.values()):
            block.close()
        log("shut down")
        os._exit(0)
    elif "id" in message:
        reply(message, error="this plugin does not handle " + str(kind))
    else:
        log("ignored", kind)


def main():
    log("plugin started")
    reader = os.fdopen(read_fd, "rb", buffering=0)
    pending = b""
    while True:
        chunk = reader.read(1 << 16)
        if not chunk:
            break
        pending += chunk
        while b"\n" in pending:
            line, pending = pending.split(b"\n", 1)
            message = json.loads(line)
            if message.get("type") not in ("block.event", "ping"):
                log("<-", line[:800].decode("utf-8", "replace"))
            try:
                handle(message)
            except Exception:
                log("failed to handle", message.get("type"), traceback.format_exc())
                if "id" in message:
                    reply(message, error="the plugin failed: " + traceback.format_exc().splitlines()[-1])
    log("server closed the pipe")
    for block in list(blocks.values()):
        block.close()


main()
