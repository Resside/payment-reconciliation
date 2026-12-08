"""Standalone read-only review report. No network requests or dependencies."""
from html import escape

LABELS = {
    'MISSING_DEBIT': 'Нет списания после SLA',
    'AMOUNT_MISMATCH': 'Не совпала сумма',
    'CURRENCY_MISMATCH': 'Не совпала валюта',
    'MULTIPLE_DEBITS': 'Несколько списаний',
    'DEBIT_ON_NON_SUCCESS': 'Списание без успешного статуса',
    'UNMATCHED_LEDGER': 'Нет платежа в срезе',
}


def render(summary, findings):
    def e(value):
        return escape(str(value), quote=True)
    rows = ''.join('<tr>' + ''.join(f'<td>{e(value)}</td>' for value in (
        r['payment_id'], LABELS[r['code']], r['currency'],
        '—' if r['expected_minor'] is None else r['expected_minor'], r['actual_minor'])) + '</tr>'
        for r in findings)
    bars = ''.join(f'<div class="bar"><span>{e(LABELS[code])}</span><b>{count}</b></div>'
                   for code, count in summary['by_code'].items())
    return '''<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Сверка платежей · Контроль операций</title>
<style>
:root{font-family:Segoe UI,Arial,sans-serif;color:#17283b;background:#f2f4f7}
*{box-sizing:border-box}body{max-width:1180px;margin:auto;padding:40px 24px}
header{border-top:5px solid #087e8b;padding-top:22px}h1{font-size:36px;letter-spacing:-1px;margin:10px 0}
.eyebrow{font-size:12px;letter-spacing:2px;color:#087e8b;font-weight:700}.muted{color:#546477;line-height:1.6}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin:30px 0}.card,section{background:white;border:1px solid #dce2e8;border-radius:10px;padding:24px}
.number{font-size:38px;font-weight:650;margin-top:10px}h2{font-size:20px;margin-top:0}.bar{display:flex;justify-content:space-between;border-bottom:1px solid #edf0f3;padding:12px 0;gap:16px}
section{margin-bottom:20px}.note{border-left:3px solid #ba751c;padding:12px 18px;background:#fff8ed;line-height:1.6}
input{font:inherit;padding:10px;border:1px solid #a6b3c1;border-radius:5px;width:100%;max-width:420px;margin:0 0 20px}
.tablewrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:13px 10px;text-align:left;border-bottom:1px solid #e4e9ee}th{color:#546477;background:#f8fafc}td:first-child{font-family:Consolas,monospace}footer{font-size:13px;color:#546477}
@media(max-width:650px){.cards{grid-template-columns:1fr}h1{font-size:28px}body{padding:24px 12px}}
@media print{input{display:none}body{padding:0}.card,section{break-inside:avoid}}
</style>
<header><div class="eyebrow">PAYMENT OPERATIONS / УЧЕБНЫЙ КЕЙС</div>
<h1>Сверка платежей и списаний</h1>
<p class="muted">Срез на ASOF · Ожидание проводки: GRACE ч · Все даты UTC</p></header>
<div class="cards"><div class="card">Платежей в срезе<div class="number">VISIBLE</div></div>
<div class="card">Ссылок с расхождениями<div class="number">AFFECTED</div></div>
<div class="card">Срабатываний правил<div class="number">FINDINGS</div></div></div>
<section><h2>Очередь проверки</h2>BARS
<p class="muted">Один платёж может нарушить несколько правил. Количество срабатываний не равно числу платежей.</p></section>
<section><h2>Детали расхождений</h2>
<label for="search" class="muted">Фильтр по ссылке, правилу или валюте</label><br>
<input id="search" placeholder="Например, case-03 или USD" type="search">
<div class="tablewrap"><table><thead><tr><th>Payment ID</th><th>Правило</th><th>Валюта</th><th>Ожидалось, minor</th><th>Списано, minor</th></tr></thead><tbody>ROWS</tbody></table></div>
<p id="empty" hidden>По этому фильтру расхождений нет.</p>
<p class="muted">minor — минимальные денежные единицы: 100 minor = 1 BYN / EUR / USD. Тире означает, что денежное сравнение для этого правила не определено.</p></section>
<div class="note">Это очередь расследования, не команда на возврат или повторное списание. Несколько проводок — кандидат на проверку, а не доказанное двойное списание. Денежные суммы разных валют не складываются.</div>
<p class="muted">Данные полностью синтетические. SLA 24 часа и модель единственного полного списания — допущения кейса, не правила конкретного банка.</p>
<footer>SQL и определения правил: sql/reconcile.sql · docs/requirements.md. Для другого среза пересчитайте отчёт командой из README.</footer>
<script>
document.getElementById('search').addEventListener('input',function(){
 const q=this.value.toLocaleLowerCase();let visible=0;
 document.querySelectorAll('tbody tr').forEach(row=>{row.hidden=!row.textContent.toLocaleLowerCase().includes(q);if(!row.hidden)visible++});
 document.getElementById('empty').hidden=visible!==0;
});
</script></html>'''.replace('ASOF', e(summary['as_of'])).replace('GRACE', e(summary['grace_hours'])).replace('VISIBLE', e(summary['visible_payments'])).replace('AFFECTED', e(summary['affected_references'])).replace('FINDINGS', e(summary['finding_rows'])).replace('BARS', bars).replace('ROWS', rows)
