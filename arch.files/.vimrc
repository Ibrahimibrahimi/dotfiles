" ============================================================
" BASICS
" ============================================================
set nocompatible
syntax on
filetype plugin indent on
set termguicolors
set hidden
set nobackup
set nowritebackup
set updatetime=300
set signcolumn=yes
set laststatus=2

" ============================================================
" INDENTATION
" ============================================================
set tabstop=4
set shiftwidth=4
set softtabstop=4
set expandtab
set autoindent

let g:indent_guides_enable_on_vim_startup = 1

" ============================================================
" SEARCH
" ============================================================
set incsearch
set hlsearch
set ignorecase
set smartcase

" ============================================================
" UI
" ============================================================
set number
set relativenumber
set cursorline
set showcmd
set wildmenu
set scrolloff=8

" ============================================================
" EDITING
" ============================================================
set backspace=indent,eol,start
set clipboard=unnamedplus
set undofile

" ============================================================
" KEY MAPPINGS (keep comments on their own lines!)
" ============================================================
let mapleader = " "

" save / quit
nnoremap <leader>w :w<CR>
nnoremap <leader>q :q<CR>

" clear search highlight
nnoremap <leader>h :nohlsearch<CR>

" toggle file explorer
nnoremap <leader>b :NERDTreeToggle<CR>

" vertical split
nnoremap <leader>sv :vsplit<CR>

" fzf
nnoremap <leader>ff :Files<CR>
nnoremap <leader>fg :Rg<CR>
nnoremap <leader>fb :Buffers<CR>

" ============================================================
" PLUGINS
" ============================================================
call plug#begin()

    " start screen
    Plug 'mhinz/vim-startify'

    " statusline
    Plug 'vim-airline/vim-airline'
    Plug 'vim-airline/vim-airline-themes'

    " LSP + completion (single stack)
    Plug 'neoclide/coc.nvim', { 'branch': 'release' }

    " fuzzy finder
    Plug 'junegunn/fzf', { 'do': { -> fzf#install() } }
    Plug 'junegunn/fzf.vim'

    " file explorer
    Plug 'preservim/nerdtree'

    " rust syntax, :RustFmt, :Cargo
    Plug 'rust-lang/rust.vim'

    " jump anywhere on screen
    Plug 'easymotion/vim-easymotion'

    " indent guides
    Plug 'nathanaelkane/vim-indent-guides'

    " colorschemes
    Plug 'dracula/vim', { 'as': 'dracula' }
    Plug 'NLKNguyen/papercolor-theme'
    Plug 'ghifarit53/tokyonight-vim'

call plug#end()

colorscheme dracula

" ============================================================
" EASYMOTION
" ============================================================
" disable default <leader><leader> mappings
let g:EasyMotion_do_mapping = 0
" lowercase also matches uppercase
let g:EasyMotion_smartcase = 1
" label keys, home row first
let g:EasyMotion_keys = 'asdfghjklqwertyuiopzxcvbnm'

" s + any text + Enter: label every match on screen, press label to jump
nmap s <Plug>(easymotion-sn)
omap s <Plug>(easymotion-tn)

" <leader>s + 2 chars: quick jump without needing Enter
nmap <leader>s <Plug>(easymotion-s2)

" jump to any line below / above
nmap <leader>j <Plug>(easymotion-j)
nmap <leader>k <Plug>(easymotion-k)

" ============================================================
" COC.NVIM (python, rust, ts, c/c++)
" ============================================================
let g:coc_global_extensions = [
      \ 'coc-pyright',
      \ 'coc-ruff',
      \ 'coc-rust-analyzer',
      \ 'coc-tsserver',
      \ 'coc-clangd',
      \ ]

" show coc status in statusline
set statusline^=%{coc#status()}

function! CheckBackspace() abort
  let col = col('.') - 1
  return !col || getline('.')[col - 1] =~# '\s'
endfunction

" Tab / Shift-Tab cycle the popup, Enter confirms
inoremap <silent><expr> <TAB>
      \ coc#pum#visible() ? coc#pum#next(1) :
      \ CheckBackspace() ? "\<Tab>" :
      \ coc#refresh()
inoremap <expr><S-TAB> coc#pum#visible() ? coc#pum#prev(1) : "\<C-h>"
inoremap <silent><expr> <CR> coc#pum#visible() ? coc#pum#confirm()
      \ : "\<C-g>u\<CR>\<c-r>=coc#on_enter()\<CR>"

" diagnostics and navigation
nmap <silent> [d <Plug>(coc-diagnostic-prev)
nmap <silent> ]d <Plug>(coc-diagnostic-next)
nmap <silent> gd <Plug>(coc-definition)
nmap <silent> gy <Plug>(coc-type-definition)
nmap <silent> gi <Plug>(coc-implementation)
nmap <silent> gr <Plug>(coc-references)
nmap <leader>rn <Plug>(coc-rename)
nmap <leader>ca <Plug>(coc-codeaction-cursor)

" hover docs on K
nnoremap <silent> K :call ShowDocumentation()<CR>
function! ShowDocumentation()
  if CocAction('hasProvider', 'hover')
    call CocActionAsync('doHover')
  else
    call feedkeys('K', 'in')
  endif
endfunction

" format on save (ruff for python, rust-analyzer/rustfmt for rust)
augroup format_on_save
  autocmd!
  autocmd BufWritePre *.py,*.rs silent! call CocAction('format')
augroup END
