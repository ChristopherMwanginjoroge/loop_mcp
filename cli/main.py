"""
LOOP Developer Agent CLI

Commands:
  loop init     — Initialize LOOP integration in a project
  loop dev      — Start development server with MCP
  loop tools    — List available LOOP MCP tools
  loop test     — Run sandbox integration tests
  loop doctor   — Validate LOOP integration configuration
  loop docs     — Show API documentation
  loop sandbox  — Sandbox testing utilities
  loop agent    — Run the developer agent on a project
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

app = typer.Typer(
    name="loop",
    help="LOOP Developer Agent — AI-powered developer platform for LOOP financial APIs",
    add_completion=False,
)
console = Console()


def _get_service():
    """Create the service layer for CLI use."""
    from decimal import Decimal

    from loop.adapters.sandbox import SandboxLoopAdapter
    from loop.auth.sandbox import SandboxAuth
    from loop.config import get_settings
    from loop.errors import ConfigurationError
    from mcp_server.service import LoopService
    from policy.engine import PolicyEngine

    settings = get_settings()

    if not settings.has_loop_credentials:
        console.print(
            Panel(
                "[red]LOOP credentials not configured.[/red]\n\n"
                "Set the following in your .env file:\n"
                "  LOOP_CONSUMER_KEY=\n"
                "  LOOP_CONSUMER_SECRET=\n"
                "  LOOP_MERCHANT_TILL=\n"
                "  LOOP_TILL_SECRET_KEY=\n\n"
                "See [bold]docs/HUMAN_INPUT_REQUIRED.md[/bold] for how to obtain these.",
                title="[red]Configuration Required[/red]",
            )
        )
        raise typer.Exit(1)

    auth = SandboxAuth(
        consumer_key=settings.loop_consumer_key,
        consumer_secret=settings.loop_consumer_secret,
        token_url=settings.loop_auth_url,
    )
    adapter = SandboxLoopAdapter(
        auth=auth,
        merchant_till=settings.loop_merchant_till,
        till_secret_key=settings.loop_till_secret_key,
        base_url=settings.loop_api_base_url,
    )
    policy = PolicyEngine(
        environment=settings.loop_environment.value,
        max_single_transaction_kes=Decimal("100000"),
    )
    return LoopService(adapter=adapter, policy=policy, settings=settings)


@app.command()
def init(
    project_path: str = typer.Argument(".", help="Path to the project to initialize"),
    framework: Optional[str] = typer.Option(None, "--framework", "-f", help="Framework (django, fastapi, express)"),
) -> None:
    """Initialize LOOP integration in a project."""
    console.print(Panel("[bold green]LOOP Developer Agent — Init[/bold green]"))

    path = Path(project_path).resolve()
    if not path.exists():
        console.print(f"[red]Project path does not exist: {path}[/red]")
        raise typer.Exit(1)

    from agent.developer_agent import ProjectInspector
    inspector = ProjectInspector(str(path))
    info = inspector.inspect()

    console.print("\n[bold]Project Analysis:[/bold]")
    table = Table()
    table.add_column("Property")
    table.add_column("Value")
    for key, value in info.items():
        table.add_row(str(key), str(value))
    console.print(table)

    detected_framework = framework or info.get("framework", "unknown")
    console.print(f"\n[bold]Detected framework:[/bold] {detected_framework}")

    # Copy .env.example if no .env exists
    env_file = path / ".env"
    env_example = Path(__file__).parent.parent / ".env.example"
    if not env_file.exists() and env_example.exists():
        import shutil
        shutil.copy(env_example, env_file)
        console.print(f"\n[green]Created .env file at {env_file}[/green]")
        console.print("[yellow]⚠️  Fill in your LOOP credentials in .env before proceeding.[/yellow]")
        console.print("[yellow]See docs/HUMAN_INPUT_REQUIRED.md for how to obtain them.[/yellow]")


@app.command()
def tools() -> None:
    """List all available LOOP MCP tools derived from official LOOP API documentation."""
    from policy.engine import TOOL_RISK_MAP, RiskLevel

    console.print(Panel(
        "[bold]LOOP MCP Tools[/bold]\nSource: https://sandbox.loop.co.ke/devportal/docs/loop-api",
        title="[bold green]Available Tools[/bold green]"
    ))

    LOOP_API_MAPPING = {
        "initiate_mpesa_stk_push": ("Mpesa Prompt API v2.0", "WRITE", "PUBLISHED", True),
        "initiate_loop_prompt": ("LOOP Prompt API v2", "WRITE", "PROTOTYPED", True),
        "get_transaction_status": ("Merchant Transaction Inquiry v1.0.0", "READ", "PUBLISHED", False),
        "list_transactions": ("MerchantTransactionHistory v1.0.0", "READ", "PUBLISHED", False),
        "pay_to_loop_till": ("Pay to LOOP till v1.0", "WRITE", "PUBLISHED", False),
        "pay_to_mpesa_till": ("Pay to M-Pesa Till v1.0", "WRITE", "PUBLISHED", False),
        "pay_to_paybill": ("Pay To Paybill v1.0", "WRITE", "PUBLISHED", False),
        "send_money_loop": ("Send Money - Loop v1.0", "SENSITIVE", "PUBLISHED", False),
        "send_money_mpesa": ("Send Money - M-Pesa v1.0", "SENSITIVE", "PUBLISHED", False),
        "send_money_pesalink": ("Send Money Pesalink v1.0", "SENSITIVE", "PUBLISHED", False),
        "reconcile_transactions": ("Local (uses LOOP data)", "READ", "LOCAL", False),
        "validate_loop_integration": ("Internal health check", "READ", "LOCAL", False),
        "list_loop_capabilities": ("Internal listing", "READ", "LOCAL", False),
    }

    table = Table(title="LOOP MCP Tools")
    table.add_column("Tool", style="bold cyan")
    table.add_column("LOOP API")
    table.add_column("Risk", justify="center")
    table.add_column("Status")
    table.add_column("Webhook", justify="center")

    risk_colors = {"READ": "green", "WRITE": "yellow", "SENSITIVE": "red"}

    for tool, (api, risk, status, webhook) in LOOP_API_MAPPING.items():
        color = risk_colors.get(risk, "white")
        table.add_row(
            tool,
            api,
            f"[{color}]{risk}[/{color}]",
            status,
            "✓" if webhook else "—",
        )

    console.print(table)

    console.print("\n[bold]Not documented by LOOP:[/bold]")
    not_documented = [
        "Balance inquiry — [LOOP INFORMATION REQUIRED]",
        "Refund/reversal — [LOOP INFORMATION REQUIRED]",
        "Settlement — [LOOP INFORMATION REQUIRED]",
        "Merchant management — [LOOP INFORMATION REQUIRED]",
    ]
    for item in not_documented:
        console.print(f"  ✗ {item}")


@app.command()
def doctor(
    project_path: str = typer.Argument(".", help="Project path"),
) -> None:
    """Validate LOOP integration configuration (loop doctor)."""
    console.print(Panel("[bold]LOOP Integration Validator[/bold]", title="[bold green]loop doctor[/bold green]"))

    async def _run():
        try:
            service = _get_service()
        except (SystemExit, Exception) as e:
            return {"overall_status": "FAILED", "error": str(e), "checks": {}}
        return await service.validate_loop_integration()

    result = asyncio.run(_run())

    overall = result.get("overall_status", "UNKNOWN")
    overall_color = {"READY": "green", "PARTIAL": "yellow", "FAILED": "red"}.get(overall, "white")

    table = Table(title="Validation Results")
    table.add_column("Check")
    table.add_column("Status", justify="center")
    table.add_column("Detail")

    status_icons = {"PASS": "✓", "FAIL": "✗", "UNKNOWN": "?"}
    status_colors = {"PASS": "green", "FAIL": "red", "UNKNOWN": "yellow"}

    for check_name, check_result in result.get("checks", {}).items():
        status = check_result.get("status", "UNKNOWN")
        detail = check_result.get("detail", "")
        color = status_colors.get(status, "white")
        icon = status_icons.get(status, "?")
        table.add_row(
            check_name,
            f"[{color}]{icon} {status}[/{color}]",
            detail,
        )

    console.print(table)
    console.print(
        f"\n[bold]Overall Status:[/bold] [{overall_color}]{overall}[/{overall_color}]"
    )

    if overall != "READY":
        console.print("\n[yellow]See docs/HUMAN_INPUT_REQUIRED.md for configuration help.[/yellow]")


@app.command()
def test(
    scenario: Optional[str] = typer.Option(None, "--scenario", "-s", help="Specific scenario to test"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run LOOP sandbox integration tests."""
    console.print(Panel("[bold]LOOP Sandbox Integration Tests[/bold]", title="[bold green]loop test[/bold green]"))

    async def _run():
        try:
            service = _get_service()
        except (SystemExit, Exception) as e:
            return [{"name": "setup", "status": "FAIL", "detail": str(e)}]

        results = []

        # Test 1: Signing verification (local)
        from loop.signing import verify_test_vector
        signing_ok = verify_test_vector()
        results.append({
            "name": "HMAC-SHA256 signing (test vector)",
            "status": "PASS" if signing_ok else "FAIL",
            "detail": (
                "Matches documented test vector"
                if signing_ok
                else "DOES NOT match — signing is broken"
            ),
            "type": "LOCAL SIMULATION",
        })

        # Test 2: Authentication (real sandbox)
        try:
            validation = await service.validate_loop_integration()
            auth_check = validation.get("checks", {}).get("authentication", {})
            results.append({
                "name": "Authentication (OAuth2 token)",
                "status": auth_check.get("status", "UNKNOWN"),
                "detail": auth_check.get("detail", ""),
                "type": "REAL LOOP SANDBOX",
            })
        except Exception as e:
            results.append({
                "name": "Authentication (OAuth2 token)",
                "status": "FAIL",
                "detail": str(e),
                "type": "REAL LOOP SANDBOX",
            })

        # Test 3: Transaction history (real sandbox if credentials are available)
        if service._settings.has_loop_credentials:  # type: ignore[attr-defined]
            try:
                history = await service.list_transactions(limit=3)
                results.append({
                    "name": "Transaction history retrieval",
                    "status": "PASS",
                    "detail": f"Retrieved {history.get('count', 0)} transactions",
                    "type": "REAL LOOP SANDBOX",
                })
            except Exception as e:
                results.append({
                    "name": "Transaction history retrieval",
                    "status": "FAIL",
                    "detail": str(e),
                    "type": "REAL LOOP SANDBOX",
                })

        return results

    results = asyncio.run(_run())

    table = Table(title="Test Results")
    table.add_column("Test")
    table.add_column("Type", style="dim")
    table.add_column("Status", justify="center")
    table.add_column("Detail")

    passed = failed = unknown = 0
    status_colors = {"PASS": "green", "FAIL": "red", "UNKNOWN": "yellow"}
    status_icons = {"PASS": "✓", "FAIL": "✗", "UNKNOWN": "?"}

    for result in results:
        status = result.get("status", "UNKNOWN")
        color = status_colors.get(status, "white")
        icon = status_icons.get(status, "?")
        if status == "PASS":
            passed += 1
        elif status == "FAIL":
            failed += 1
        else:
            unknown += 1

        table.add_row(
            result.get("name", ""),
            result.get("type", ""),
            f"[{color}]{icon} {status}[/{color}]",
            result.get("detail", ""),
        )

    console.print(table)
    console.print(
        f"\n[bold]Results:[/bold] "
        f"[green]{passed} passed[/green], "
        f"[red]{failed} failed[/red], "
        f"[yellow]{unknown} unknown[/yellow]"
    )

    if failed > 0:
        console.print("\n[red]Some tests failed. Run 'loop doctor' for configuration help.[/red]")


@app.command()
def docs(
    api: Optional[str] = typer.Argument(None, help="Specific API to look up"),
) -> None:
    """Show LOOP API documentation."""
    docs_path = Path(__file__).parent.parent / "docs" / "LOOP_API_INVENTORY.md"

    if api:
        console.print(f"[bold]Documentation for:[/bold] {api}")
        console.print(f"[dim]See full docs at: {docs_path}[/dim]")
        console.print("\n[bold]Available APIs (from official documentation):[/bold]")
        apis = [
            "Authorisation — OAuth2 token lifecycle",
            "Mpesa Prompt — M-Pesa STK Push (NEO_MRCHNT_STK)",
            "LOOP Prompt — Request-to-Pay (NEO_MRCHNT_RTP, PROTOTYPED)",
            "Merchant Transaction Inquiry — Status lookup (MRCHNT_TXN_INQUIRY)",
            "MerchantTransactionHistory — Recent transactions (MRCHNT_TXN_HISTORY)",
            "Pay to LOOP till — Inter-LOOP payments (MRCHNT_PAYMENTS)",
            "Pay to M-Pesa Till — Buy goods (MRCHNT_PAYMENTS)",
            "Pay To Paybill — M-Pesa paybill (MRCHNT_PAYMENTS)",
            "Send Money - Loop — Payout to LOOP wallet (MRCHNT_SENDMONEY)",
            "Send Money - M-Pesa — Payout to M-Pesa (MRCHNT_SENDMONEY)",
            "Send Money Pesalink — Payout to bank (MRCHNT_SENDMONEY)",
        ]
        for api_name in apis:
            console.print(f"  • {api_name}")
    else:
        console.print(Panel(
            f"[bold]LOOP API Inventory[/bold]\n\n"
            f"Documentation: {docs_path}\n"
            f"Source: https://sandbox.loop.co.ke/devportal/docs/loop-api\n\n"
            f"Run: [bold]loop docs <api-name>[/bold] for specific API info",
            title="LOOP API Documentation",
        ))


@app.command()
def sandbox(
    action: str = typer.Argument("status", help="Action: status, tills, test-signing"),
) -> None:
    """LOOP sandbox utilities."""
    if action == "tills":
        console.print(Panel(
            "[bold]Sandbox Test Credentials[/bold]\n"
            "(From official LOOP documentation)\n\n"
            "Merchant Tills: 133238, 133239, 133240\n"
            "Shared Secret Key: [yellow]hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8[/yellow]\n\n"
            "[dim]Note: Consumer Key and Consumer Secret must be obtained\n"
            "from the Developer Portal after registration.[/dim]",
            title="Sandbox Test Tills",
        ))

    elif action == "test-signing":
        from loop.signing import verify_test_vector
        result = verify_test_vector()
        if result:
            console.print("[bold green]✓ HMAC-SHA256 signing test vector verified[/bold green]")
            console.print("[dim]Test vector from official LOOP documentation:[/dim]")
            console.print("  secret: hyqd7bwMr9Kv-C5PW4n7uF4TiMnMp_hyvyhYYkYlcU8")
            console.print("  till:   133239")
            console.print("  ts:     2026-07-21T08:47:12Z")
            console.print("  nonce:  c2a91b7e-4d05-4f8a-a3c6-9e1f5d7b2a48")
            console.print("  → sig:  8b48798149f4f71095dabbeea88c116730fb56f18c90970b39d992442f9561c9")
        else:
            console.print("[bold red]✗ HMAC-SHA256 signing test vector FAILED[/bold red]")
            console.print("[red]Signing implementation is incorrect![/red]")

    else:
        console.print(f"[bold]Sandbox Status[/bold]")
        console.print(f"  URL: https://sandbox.loop.co.ke/gateway")
        console.print(f"  Auth: https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token")
        console.print(f"\nActions: status, tills, test-signing")


@app.command()
def dev(
    port: int = typer.Option(8001, "--port", "-p", help="MCP server port"),
) -> None:
    """Start the LOOP MCP server for development."""
    console.print(Panel(
        f"[bold green]Starting LOOP MCP Server[/bold green]\n\n"
        f"Port: {port}\n"
        f"Mode: stdio (for MCP client connection)\n\n"
        f"The MCP server communicates via stdio.\n"
        f"Connect your MCP client to this process.",
        title="LOOP MCP Server",
    ))

    from mcp_server.server import run_server
    asyncio.run(run_server())


@app.command()
def agent(
    request: str = typer.Argument(..., help="What you want to build or integrate"),
    project_path: str = typer.Option(".", "--project", "-p"),
) -> None:
    """Run the LOOP Developer Agent on a project."""
    from loop.config import get_settings

    settings = get_settings()

    provider = os.environ.get("AGENT_PROVIDER", "mistral").lower()
    api_key = ""
    if provider == "mistral":
        api_key = os.environ.get("MISTRAL_API_KEY", "")
        if not api_key:
            console.print(
                "[red]MISTRAL_API_KEY not set in .env — required when AGENT_PROVIDER=mistral.[/red]\n"
                "Get your key at: https://console.mistral.ai"
            )
            raise typer.Exit(1)
    else:
        api_key = getattr(settings, "anthropic_api_key", "") or os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            console.print(
                "[red]ANTHROPIC_API_KEY not set in .env — required when AGENT_PROVIDER=anthropic.[/red]\n"
                "Get your key at: https://console.anthropic.com"
            )
            raise typer.Exit(1)

    model = os.environ.get("AGENT_MODEL", "")

    console.print(Panel(
        f"[bold green]LOOP Developer Agent[/bold green]\n\n"
        f"Request: {request}\n"
        f"Project: {project_path}",
        title="Agent Mode",
    ))

    from agent.developer_agent import DeveloperAgent, ProjectInspector

    # Inspect project
    console.print("\n[bold]Step 1: Inspecting project...[/bold]")
    inspector = ProjectInspector(project_path)
    project_info = inspector.inspect()
    console.print(json.dumps(project_info, indent=2))

    # Create integration plan
    console.print("\n[bold]Step 2: Creating integration plan...[/bold]")
    agent_instance = DeveloperAgent(
        api_key=api_key,
        provider=provider,
        model=model or None,
    )
    plan = agent_instance.create_integration_plan(project_info, request)
    console.print(plan)

    console.print("\n[bold]Step 3: Validating LOOP integration...[/bold]")
    async def _validate():
        try:
            service = _get_service()
            return await service.validate_loop_integration()
        except Exception as e:
            return {"overall_status": "FAILED", "error": str(e)}

    validation = asyncio.run(_validate())
    console.print(json.dumps(validation, indent=2))


if __name__ == "__main__":
    app()
