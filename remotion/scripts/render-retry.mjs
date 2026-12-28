export function retryable(err,attempt) {
  if(attempt>=2) return false;
  const reason=String(err?.name)+" "+String(err?.message||err);
  if(/ZodError|invalid props|unsupported scene|required property|invalid enum|invalid composition|abort|cancel/i.test(reason))return false;
  return /ECONNRESET|EAI_AGAIN|ETIMEDOUT|browser (?:has )?(?:disconnected|crashed)|target closed|socket hang up|EAGAIN/i.test(reason);
}
