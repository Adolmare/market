"""Small, testable environment parser; errors contain names, not secrets."""
def flag(env,name,default=False):
    value=env.get(name)
    if value is None:return default
    value=value.strip().lower()
    if value in ('1','true','yes','on'):return True
    if value in ('0','false','no','off'):return False
    raise ValueError(f'{name}: valor booleano inválido')

def required(env,name,min_length=1):
    value=env.get(name,'').strip()
    if len(value)<min_length or value.lower().startswith(('change-me','replace-me','cambiar-','example-','local-only')):
        raise ValueError(f'{name}: configura un valor real de al menos {min_length} caracteres')
    return value

def csv(env,name,default=''):
    return [x.strip() for x in env.get(name,default).split(',') if x.strip()]
