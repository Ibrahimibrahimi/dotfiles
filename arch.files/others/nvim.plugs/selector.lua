
-- select whatever inside the function

-- lua/plugins/textobjects.lua
return {
  "nvim-treesitter/nvim-treesitter-textobjects",
  branch = "main",
  dependencies = { "nvim-treesitter/nvim-treesitter" },
  config = function()
    require("nvim-treesitter-textobjects").setup({ select = { lookahead = true } })
    local select = require("nvim-treesitter-textobjects.select").select_textobject

    vim.keymap.set({ "x", "o" }, "af", function() select("@function.outer", "textobjects") end)
    vim.keymap.set({ "x", "o" }, "if", function() select("@function.inner", "textobjects") end)
    vim.keymap.set({ "x", "o" }, "ac", function() select("@class.outer", "textobjects") end)
    vim.keymap.set({ "x", "o" }, "ic", function() select("@class.inner", "textobjects") end)
  end,
}
