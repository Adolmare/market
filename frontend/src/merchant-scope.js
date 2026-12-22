// Filtra por ID estable, nunca por nombre comercial.
export function scopeRows(rows, businessId) {
  if (businessId == null || !Array.isArray(rows)) return [];
  return rows.filter(row => row.business != null && String(row.business) === String(businessId));
}
export function merchantMetrics(orders) {
  const delivered = orders.filter(o => o.status === 'delivered');
  return {pending:orders.filter(o=>o.status==='pending').length,processing:orders.filter(o=>['accepted','preparing','on_way'].includes(o.status)).length,delivered:delivered.length,sales:delivered.reduce((sum,o)=>sum+Number(o.total)-Number(o.delivery_fee),0)};
}
