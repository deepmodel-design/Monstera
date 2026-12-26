"""Private fixture Trader viewer; no state mutation or real trading CLI."""
import argparse,getpass,sys,tempfile,threading,warnings,json
from pathlib import Path
from urllib.request import build_opener,HTTPCookieProcessor,ProxyHandler
from urllib.error import HTTPError
from http.cookiejar import CookieJar
from monstera.terminal import private_console
from monstera.fixture_backup import no_symlink,ensure_disjoint
from monstera.trader_viewer import TraderServer,VerifiedBackup,TypedHistoryProjection,serve

def self_test():
    # Use only deliberately nonexistent fixture path; no user data or writes.
    # A real authenticated local HTTP request tests the actual exposed routes.
    with tempfile.TemporaryDirectory(prefix="monstera-trader-probe-") as folder:
        root=Path(folder)/"nonexistent-state"
        with TraderServer(root,0) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                opener=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
                with opener.open(server.launch_url,timeout=4) as response:
                    html=response.read().decode()
                    if "approved" not in html.lower() or "fictional" not in html.lower():
                        raise ValueError("approved-only view unavailable")
                base="http://"+server.expected_host
                with opener.open(base+"/fixture?tab=health",timeout=4) as response:
                    page=response.read().decode()
                    if "FICTIONAL" not in page or "missing" not in page.lower():
                        raise ValueError("missing fixture must be labelled")
                try:build_opener(ProxyHandler({})).open(base+"/fixture",timeout=4)
                except HTTPError as exc:
                    if exc.code!=401:raise
                else:raise ValueError("unauthenticated route served")
                if root.exists():raise ValueError("viewer unexpectedly created state")
            finally:server.shutdown();t.join(timeout=5)
    print("Monstera private Trader viewer self-test OK")

def main():
    parser=argparse.ArgumentParser(description="Monstera private fictional Trader viewer")
    parser.add_argument("--state-dir")
    parser.add_argument("--port",type=int,default=8790)
    parser.add_argument("--open",action="store_true")
    parser.add_argument("--backup")
    parser.add_argument("--fixture-id")
    parser.add_argument("--typed-journal")
    parser.add_argument("--typed-authority")
    parser.add_argument("--typed-receipt")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        if args.state_dir or args.backup or args.fixture_id or args.open or args.typed_journal or args.typed_authority or args.typed_receipt:parser.error("self-test takes no private state or backup")
        self_test();return
    if not args.state_dir:parser.error("select a private fictional state directory")
    if bool(args.backup)!=bool(args.fixture_id):parser.error("supply both backup and fixture identity")
    typed=None
    if any((args.typed_journal,args.typed_authority,args.typed_receipt)) and not all((args.typed_journal,args.typed_authority,args.typed_receipt)):parser.error("supply typed journal, independent authority and caller-pinned receipt together")
    root=no_symlink(args.state_dir)
    # Installed app directory is program-only. Reject nested or ancestor state.
    app=Path(sys.argv[0]).absolute()
    if app.parent.name=="trader-versions":
        ensure_disjoint(root,app.parent.parent)
        if args.backup:ensure_disjoint(no_symlink(args.backup),app.parent.parent)
        for name in (args.typed_journal,args.typed_authority,args.typed_receipt):
            if name:ensure_disjoint(no_symlink(name),app.parent.parent)
    verified=None
    if args.backup:
        if not private_console():parser.error("private interactive recovery secret required")
        # Isolated -S runner intentionally cannot import external site packages.
        # Fail closed before requesting a secret if crypto is unavailable.
        from monstera.fixture_backup import crypto
        crypto()
        with warnings.catch_warnings():
            warnings.simplefilter("error",getpass.GetPassWarning)
            secret=getpass.getpass("Fixture recovery secret: ").encode()
        try:verified=VerifiedBackup(args.backup,secret,args.fixture_id)
        finally:del secret
    if args.typed_journal:
        receipt_path=no_symlink(args.typed_receipt)
        if not receipt_path.is_file() or receipt_path.stat().st_size>2048:parser.error("small caller-pinned receipt file required")
        typed=TypedHistoryProjection(args.typed_journal,args.typed_authority,json.loads(receipt_path.read_text()))
    serve(root,args.port,args.open,verified,typed)

if __name__=="__main__":main()
