# Copilot demo guide

Follow the [demo walkthrough](demo-walkthrough.md) to install the Windows dependencies and set up the Python virtual environment. Then run this from the repository root in PowerShell:

```powershell
.\demo.ps1
```

The launcher prepares the local SQLite demo, loads synthetic records and audit guidance, runs the audit, and starts Django and Vite. It prompts you to create a local superuser if one does not exist. Open the dashboard at <http://localhost:5173/>.

1. In the dashboard, select **Official sign in** and sign in with an official or administrator account. Open **Copilot**.
2. Enter an English or Odia question in the chat box and select **Ask**. Use district names as saved in JalSetu. With the seeded dataset, replace Kalahandi with **Demo Kalahandi** and Ganjam with **Demo Ganjam** in the questions below. Otherwise, the offline lookup may search across all districts.

   | Try | What to show |
   | --- | --- |
   | `Which schemes in Kalahandi had the highest estimated losses this month?` | The ranking uses saved balances for the last 30 days through today. Show the estimates in cubic metres and the chart if matching balances are available. |
   | `Show open critical alerts in Ganjam.` | Review matching unresolved critical alerts. The answer says when none match. |
   | `What does the water audit guidance say about estimated losses?` | In offline mode, the word “losses” routes this question to the loss ranking. For an operational guidance answer, ask `What does the water audit guidance say about pumped volume and delivery?` and show the excerpt from the saved water audit notes. |
   | `Kalahandi ରେ କେଉଁ ଯୋଜନାରେ ଅଧିକ ଜଳ କ୍ଷୟ?` | Enter the Odia question in the same chat box. The offline ranking uses Odia framing and keeps the saved scheme names as recorded. |

3. In **Audit report**, select **District** or **Scheme** under **Report scope**, choose a district or scheme, and select **Last 7 days** or **Last 30 days**. Click **Generate report**, review the preview, then click **Download .md** to save `jalsetu-audit-report.md`.

With no LLM API key configured, supported questions use offline answers drawn from saved audit records, alerts, and guidance. If matching records are missing, Copilot can report that no data matches. The Markdown report is built from saved records and works without an LLM key.

Reported water losses are estimates based on pump logs and estimated delivery. Treat advice as a prompt for field verification. Only field checks can confirm a finding.
