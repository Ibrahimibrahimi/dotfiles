return {
  -- Rust LSP, runnables, debuggables, etc.
  {
    "mrcjkb/rustaceanvim",
    version = "^6",
    lazy = false, -- already lazy-loads itself on Rust filetypes
    init = function()
      vim.g.rustaceanvim = {
        server = {
          on_attach = function(_, bufnr)
            local map = function(keys, fn, desc)
              vim.keymap.set("n", keys, fn, { buffer = bufnr, desc = desc })
            end
            map("<leader>ca", function() vim.cmd.RustLsp("codeAction") end, "Code action")
            map("K", function() vim.cmd.RustLsp({ "hover", "actions" }) end, "Hover actions")
            map("<leader>rr", function() vim.cmd.RustLsp("runnables") end, "Runnables")
            map("<leader>rt", function() vim.cmd.RustLsp("testables") end, "Testables")
            map("<leader>rd", function() vim.cmd.RustLsp("debuggables") end, "Debuggables")
            map("<leader>re", function() vim.cmd.RustLsp("expandMacro") end, "Expand macro")
            map("<leader>rc", function() vim.cmd.RustLsp("openCargo") end, "Open Cargo.toml")
            map("J", function() vim.cmd.RustLsp("joinLines") end, "Join lines")
          end,
          default_settings = {
            ["rust-analyzer"] = {
              check = { command = "clippy" }, -- run clippy instead of cargo check
              cargo = { allFeatures = true },
            },
          },
        },
      }
    end,
  },

  -- Cargo.toml dependency help
  {
    "saecki/crates.nvim",
    event = "BufRead Cargo.toml",
    opts = {
      lsp = { enabled = true, actions = true, completion = true, hover = true },
    },
  },

  -- Completion
  {
    "saghen/blink.cmp",
    version = "1.*",
    opts = {
      keymap = { preset = "default" }, -- <C-y> accept, <C-space> open
      sources = { default = { "lsp", "path", "snippets", "buffer" } },
    },
  },

  -- Syntax highlighting
  {
    "nvim-treesitter/nvim-treesitter",
    build = ":TSUpdate",
    opts = { ensure_installed = { "rust", "toml" }, highlight = { enable = true } },
  },

  -- Format on save with rustfmt
  {
    "stevearc/conform.nvim",
    opts = {
      formatters_by_ft = { rust = { "rustfmt" } },
      format_on_save = { timeout_ms = 1000, lsp_format = "fallback" },
    },
  },
}
