export async function request(path, {token, method='GET', body}={}) {
  const response = await fetch(`/api${path}`, {method, headers: {...(token ? {Authorization:`Bearer ${token}`} : {}), ...(body !== undefined ? {'Content-Type':'application/json'} : {})}, ...(body !== undefined ? {body:JSON.stringify(body)} : {})});
  if (response.status===204) return null;
  const data=await response.json();
  if (!response.ok) {
    const message=Array.isArray(data.detail) ? data.detail.map(e=>`${e.loc.at(-1)}: ${e.msg}`).join('; ') : data.detail;
    const error=new Error(message || 'Request failed'); error.status=response.status; throw error;
  }
  return data;
}
