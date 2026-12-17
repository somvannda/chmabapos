import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Rendering is not available in this suite, so pin the wiring that makes an
// operating cost reachable and the profit-and-loss statement visible. Before
// this, reports stopped at gross margin: rent and wages had nowhere to go.
const reading = (relative) => readFileSync(new URL(relative, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const apiSource = reading("../api.js");
const expenses = reading("../features/expenses.jsx");
const reports = reading("../features/reports.jsx");
const workspace = reading("../features/workspace.jsx");
const roleViews = reading("./roleViews.js");
const routing = reading("../routing.js");

test("expenses: the client exposes the ledger endpoints", () => {
  assert.match(apiSource, /createExpense:\s*\(token, storeId, body\)/, "api.js must create an expense");
  assert.match(apiSource, /updateExpense:\s*\(token, storeId, id, body\)/, "api.js must update an expense");
  assert.match(apiSource, /voidExpense:\s*\(token, storeId, id\)/, "api.js must void a posted expense");
  assert.match(apiSource, /submitExpense:\s*\(token, storeId, id\)/, "api.js must submit a draft");
  assert.match(apiSource, /expenseCategories:\s*\(token, params = \{\}\)/, "api.js must read the chart of accounts");
});

test("expenses: the ledger view offers the full lifecycle", () => {
  assert.match(expenses, /api\.createExpense\(token, storeId, body\)/, "the form must create an expense");
  assert.match(expenses, /api\.voidExpense\(token, storeId, expense\.id\)/, "a posted row must be voidable");
  assert.match(expenses, /api\.submitExpense\(token, storeId, expense\.id\)/, "a draft must be postable");
  assert.match(expenses, /recurrence: form\.recurrence/, "the form must send a repeat schedule");
  assert.match(expenses, /api\.uploadMediaAsset\(token, file\)/, "a receipt photo must be attachable");
});

test("expenses: a company-wide cost can be split across stores", () => {
  assert.match(expenses, /Split across stores/, "the form must offer an allocation editor");
  assert.match(expenses, /Allocated percentages must total 100%/, "the prompt must enforce a full split");
  assert.match(expenses, /body\.allocations = allocationRows/, "the split must travel with the expense body");
  assert.match(expenses, /expense\.allocations\?\.length/, "the ledger must show how a shared cost was split");
});

test("expenses: the view is mounted, routed and owner/manager only", () => {
  assert.match(workspace, /import \{ LiveExpensesView \} from "\.\/expenses"/, "the workspace must import the view");
  assert.match(workspace, /expenses: <LiveExpensesView/, "the view must be mounted");
  assert.match(workspace, /\{ id: "expenses", label: "Expenses"/, "the sidebar must offer Expenses");
  assert.match(roleViews, /expenses: \["owner", "manager"\]/, "cashiers must not read the money ledger");
  assert.match(roleViews, /expenses: "expenses\.view"/, "a custom role needs the expense permission");
  assert.match(routing, /expenses: "expenses"/, "the view must round-trip through the URL");
});

test("profit and loss: reports fetch the statement and render it", () => {
  assert.match(apiSource, /profitLoss:\s*\(token, storeId, params = \{\}\)/, "api.js must expose the P&L report");
  assert.match(reports, /setProfitLoss\(await api\.profitLoss\(token, storeId, params\)\)/, "reports must load the statement");
  assert.match(reports, /<ProfitLossSection report=\{profitLoss\}/, "reports must render the statement");
  assert.match(reports, /Cost of goods sold/, "the statement must name cost of goods");
  assert.match(reports, /Operating expenses/, "the statement must name operating expenses");
  assert.match(reports, /Stock purchases are not counted/, "the statement must explain that stock is an asset");
});

test("budget: the ledger can plan a month and compare it with spend", () => {
  assert.match(apiSource, /expenseBudgets:\s*\(token, storeId, params = \{\}\)/, "api.js must read the monthly budget");
  assert.match(apiSource, /setExpenseBudgets:\s*\(token, storeId, body\)/, "api.js must save the monthly budget");
  assert.match(apiSource, /expenseBudgetCsv:\s*\(token, storeId, params = \{\}\)/, "api.js must export the monthly budget");
  assert.match(expenses, /api\.expenseBudgetCsv\(token, storeId, \{/, "the card must export the monthly budget");
  assert.match(expenses, /function BudgetModal/, "the page must offer a budget editor");
  assert.match(expenses, /api\.setExpenseBudgets\(token, storeId, \{/, "the editor must save through the endpoint");
  assert.match(expenses, /Budget vs actual/, "the page must show the variance card");
  assert.match(expenses, /over budget/i, "an overspent category must be called out");
});

test("cash flow: reports fetch and render the cash statement", () => {
  assert.match(apiSource, /cashFlow:\s*\(token, storeId, params = \{\}\)/, "api.js must expose the cash-flow report");
  assert.match(reports, /setCashFlow\(await api\.cashFlow\(token, storeId, params\)\)/, "reports must load cash flow");
  assert.match(reports, /<CashFlowSection report=\{cashFlow\}/, "reports must render the cash statement");
  assert.match(reports, /Cash buybacks/, "the statement must name buyback payouts");
  assert.match(reports, /Cash only/, "the card must say that it excludes digital settlements");
});

test("exports: the accountant can download the statement and the ledger", () => {
  assert.match(apiSource, /profitLossCsv:\s*\(token, storeId, params = \{\}\)/, "api.js must expose the P&L CSV");
  assert.match(apiSource, /expensesCsv:\s*\(token, storeId, params = \{\}\)/, "api.js must expose the expense CSV");
  assert.match(reports, /api\.profitLossCsv\(token, storeId/, "reports must call the P&L export");
  assert.match(reports, /P&L CSV/, "reports must offer the export button");
  assert.match(expenses, /api\.expensesCsv\(token, storeId/, "the ledger must call its export");
  assert.match(expenses, /> Export</, "the ledger must offer an export button");
});

test("consolidated profit and loss: all stores render one translated statement", () => {
  assert.match(apiSource, /consolidatedProfitLoss:\s*\(token, params = \{\}\)/, "api.js must expose the consolidated P&L");
  assert.match(apiSource, /consolidatedProfitLossCsv:\s*\(token, params = \{\}\)/, "api.js must export the consolidated P&L");
  assert.match(reports, /api\.consolidatedProfitLoss\(token, params\)/, "reports must load the consolidated P&L");
  assert.match(reports, /api\.consolidatedProfitLossCsv\(token, params\)/, "reports must export the consolidated P&L");
  assert.match(reports, /<ConsolidatedProfitLossSection report=\{consolidatedPnl\}/, "reports must render it");
  assert.match(apiSource, /consolidatedCashFlow:\s*\(token, params = \{\}\)/, "api.js must expose consolidated cash flow");
  assert.match(reports, /api\.consolidatedCashFlow\(token, params\)/, "reports must load consolidated cash flow");
  assert.match(reports, /<ConsolidatedCashFlowSection report=\{consolidatedCashFlow\}/, "reports must render consolidated cash flow");
  assert.match(apiSource, /consolidatedCashFlowCsv:\s*\(token, params = \{\}\)/, "api.js must export consolidated cash flow");
  assert.match(reports, /api\.consolidatedCashFlowCsv\(token, params\)/, "reports must export consolidated cash flow");
  assert.match(reports, /Profit &amp; loss — all stores/, "the card must say it covers all stores");
  assert.match(reports, /company-wide expenses not allocated/, "company-wide costs must be explained");
});
