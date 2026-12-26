-- Zed in Rex: the zed plugin, Ctrl+Cmd+Z and the keys that go to Zed. See rex/README.md.
-- ~/.config/rex/zed.lua is a link to this file, and ~/.config/rex/init.lua loads it with require("zed").
local terminal = "com.superlogical.terminal"

-- The link leads here, so the real path of this file gives the repo.
local source = debug.getinfo(1, "S").source:gsub("^@", "")
local repo = rex.fs.realpath(source):match("^(.*)/rex/[^/]+$")

-- Zed as a Rex block type, dev.local.zed.editor.
rex.plugin{
  name    = "zed",
  command = { "/opt/homebrew/bin/python3", "-I", repo .. "/rex/zed_plugin.py" },
}

-- The project in a full Zed, beside the focused pane (Ctrl+Cmd+Z).
-- If the tab already has a Zed with the project, it goes to that one.
local function zed_action(name, title, zed_name)
  rex.action{
    name     = name,
    title    = title,
    keywords = "zed editor code folder project git",
    run      = function(ctx)
      local pwd = rex.block.call(terminal, "pwd", { block_id = ctx.block_id })
      local home = os.getenv("HOME")
      local command = {
        repo .. "/rex/bin/zed-rex-open",
        "--block", ctx.block_id,
        "--cwd", pwd and pwd.pwd and pwd.pwd:gsub("^file://[^/]*", "") or home,
      }
      if zed_name then
        table.insert(command, "--action")
        table.insert(command, zed_name)
      end
      local result, err = rex.exec(command, { timeout = 30 })
      if err ~= nil then error(err, 0) end
      if not result.ok then error(result.stderr, 0) end
    end,
  }
end
zed_action("zed_open", "Zed: Open Folder")
zed_action("zed_git_panel", "Zed: Git Panel", "git_panel::FocusEditor")
zed_action("zed_git_graph", "Zed: Git Graph", "git_graph::Open")
rex.bind("ctrl+cmd+z", "zed_open")
rex.bind("cmd+k", "zed_git_panel")
rex.bind("cmd+9", "zed_git_graph")

-- Cmd+1 and Cmd+2 go to Zed when it has the focus. Elsewhere they go to a tab, as by default.
rex.action{
  name  = "zed_or_tab",
  title = "Go to Tab, or Zed Panel",
  args  = { index = "integer" },
  run   = function(ctx, args)
    local process = ctx.block_id and rex.block.call(terminal, "process", { block_id = ctx.block_id })
    local zed_block = ctx.block_id and rex.block.call("dev.local.zed", "path", { block_id = ctx.block_id })
    if zed_block or (process and process.foreground and process.foreground.name == "zed") then
      -- A block's write method belongs to its creator: the zed plugin's, or the terminal's for zed-rex in a shell.
      -- The data is Cmd+digit in the Kitty keyboard protocol.
      local _, err = rex.block.call(zed_block and "dev.local.zed" or terminal, "write", {
        block_id = ctx.block_id,
        data     = "\27[" .. (48 + args.index) .. ";9u",
      })
      if err ~= nil then error(err, 0) end
    else
      rex.client.queue("client.tab.goto", { index = args.index })
    end
  end,
}
rex.bind("cmd+1", "zed_or_tab", { index = 1 })
rex.bind("cmd+2", "zed_or_tab", { index = 2 })
