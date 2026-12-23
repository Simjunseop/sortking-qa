"""Apply the v0.3 playtest to an in-memory copy of the v3.2 page."""

from importlib.resources import files

ASSETS = files("sk_insights")


def patch_game(html):
    def swap(old, new):
        nonlocal html
        if html.count(old) != 1:
            raise ValueError(
                "정렬왕 v3.2 게임 파일을 확인하세요. 연결 위치 → " + old[:48]
            )
        html = html.replace(old, new, 1)

    def section(first, last, content):
        nonlocal html
        if (
            html.count(first) != 1
            or html.count(last) != 1
            or html.index(first) >= html.index(last)
        ):
            raise ValueError("게임 규칙의 구조를 확인하세요. 연결 위치 → " + first)
        html = html[: html.index(first)] + content + "\n" + html[html.index(last) :]

    section(
        "function generate(n,seed)",
        "function flip(b,a)",
        ASSETS.joinpath("balance.js").read_text(encoding="utf-8"),
    )
    section(
        "function doAdd(count)",
        "function commit()",
        ASSETS.joinpath("balance_ui.js").read_text(encoding="utf-8"),
    )
    # Only remove the legacy hint implementation; the new one is next to doAdd.
    section("function requestHint(){if(S.finished)", "function select(a,j)", "")
    # Use exactly the same input controller in the two playable boards and on /game.
    section(
        "for(let id of ['board','buffer']){let el=$(id);el.addEventListener('pointerdown'",
        "setInterval(()=>{if(S&&!S.finished",
        ASSETS.joinpath("card_input.js").read_text(encoding="utf-8")
        + """
connectSortKingCards([$('board'),$('buffer')],{
  board:()=>S.b,
  finished:()=>S.finished,
  allowed:(a,z,k)=>canMove(S.b,G.cfg,a,z,k),
  selected:()=>!!sel,
  move:doMove,flip:doFlip,
  tap:(a,j)=>{
    if(j!==null)select(a,j);
    else if(sel&&sel.a!==a)doMove(sel.a,a,sel.k);
    else{sel=null;hint=null;notice='';render()}
  },
  clear:()=>{sel=null;hint=null;notice='';render()},
  reserved:()=>{
    sel=null;hint=null;notice='대기 자리는 카드를 받으면 열려요. 초록색 빈칸으로 옮겨 주세요.';render()
  },
  icon:i=>ICON[i],color:i=>COLORS[i],
  dragging:k=>{$('msg').textContent=k+'장 이동 중 · 초록색 테두리 안에 놓으세요.'}
});""",
    )
    swap(
        "</head>",
        "<style>"
        + ASSETS.joinpath("card_input.css").read_text(encoding="utf-8")
        + "</style></head>",
    )
    swap("const KEY='sortking-v32'", "const KEY='sortking-v33-playtest'")
    swap(
        "moves:0,flips:0,used:0,hints:0",
        "moves:0,flips:0,used:0,bufferUses:0,batchAdds:0,lastOp:null,hints:0",
    )
    swap("S.flips++;sound(560)", "S.flips++;S.lastOp='flip';sound(560)")
    swap(
        "S.moves++;sound();commit()",
        """S.moves++;
    S.lastOp=(a<10&&z>=10)?'buffer':'move';
    if(S.lastOp==='buffer')S.bufferUses=(S.bufferUses||0)+1;
    sound();commit()""",
    )
    swap(
        "보관함에는 빈 칸에 한 장만 놓을 수 있어요.",
        "비어 있는 보관함에 한 장만 놓을 수 있어요.",
    )
    swap(
        "공개 카드만 옮길 수 있으며 줄의 최대 장수를 넘길 수 없어요.",
        "빈칸에 공개된 카드만 옮길 수 있어요. 대기 자리는 카드를 받으면 열려요.",
    )
    swap("<span>한 칸에 한 장</span>", '<span id="bufferNote">한 칸에 한 장</span>')
    swap(
        '<span class="version">v3.2</span>',
        '<span class="version">v3.3 · 조작 수정판 0.3.2</span>',
    )
    swap("뒤집어! 정렬왕 v3.2</title>", "뒤집어! 정렬왕 · 보관함 플레이테스트</title>")
    swap(
        "자동 배치할 수 있어요. +10장은 자동 배치되며 빈 공간만큼만 추가합니다.",
        "순서대로 받을 수 있어요. +10장은 차례로 한 열에 한 장씩 넣고 가득 찬 열은 건너뛰어요.",
    )
    swap(
        "처음에는 카드의 약 75~80%만 배치됩니다. 대기 카드를 모두 추가해야 완료됩니다. +1장은 자동 또는 지정한 열로 추가됩니다. +10장은 빈 공간만큼 자동으로 추가됩니다.",
        "‘빈칸’은 자유롭게 사용하고 ‘대기’ 칸은 대기 카드를 받으면서 차례로 엽니다. +1장은 순서대로 또는 지정한 열에, +10장은 열 순서대로 받습니다. 끝까지 가면 1열부터 다시 돌며 가득 찬 열은 건너뜁니다. 남은 수량만큼만 받아요.",
    )
    swap(
        "보관함은 한 칸에 한 장만 담을 수 있어요.",
        "보관함은 한 칸에 한 장만 담을 수 있어요. 두 열의 맨 위를 맞바꾸려면 한 장을 보관하고 다른 열에서 한 장을 가져온 뒤 보관한 카드를 옮겨 보세요.",
    )
    swap(
        "S.mode==='stage'?'s'+S.n:S.mode==='daily'?'d'+S.seed:'endless'];$('record').textContent=",
        "S.mode==='stage'?'s'+S.n:S.mode==='daily'?'d'+S.seed:'endless'];panelStatus();$('record').textContent=",
    )
    # When a player selects +1 manually during the draw, the newly opened spot is also usable.
    swap(
        "$('add1').onclick=()=>doAdd(1);",
        "$('target').onchange=()=>panelStatus();$('add1').onclick=()=>doAdd(1);",
    )
    swap(
        "</head>",
        """<style>
.empty-card.reserved{background:repeating-linear-gradient(-45deg,#f1eee4 0 5px,#f7f4ec 5px 10px);
 border:1px solid #dfd6bc;color:#846739;font-size:11px}
.empty-card:not(.reserved){background:#e6f5ea;color:#226749;border:1px dashed #83ac90}
#buffer .slot:empty,#buffer .slot{border-color:#84b19e}
@media(max-width:680px){.empty-card.reserved,.empty-card:not(.reserved){font-size:9px;letter-spacing:-.6px}}
</style></head>""",
    )
    return html.replace("sortking-v32-", "sortking-v33-playtest-")
