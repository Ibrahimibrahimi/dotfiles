-- select & jump to specific word on same file
-- lua/plugins/flash.lua
return {
  "folke/flash.nvim",
  event = "VeryLazy",
  keys = {
    { "s", mode = { "n", "x", "o" }, function() require("flash").jump() end, desc = "Flash jump" },
  },
}
