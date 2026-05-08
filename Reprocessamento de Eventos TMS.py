import requests
import json
import os
from dotenv import load_dotenv

load_dotenv()

# --- CONFIGURAÇÕES ---
NR_ACCOUNT_ID = os.getenv("NR_ACCOUNT_ID")
NR_API_KEY    = os.getenv("NR_API_KEY")
IP_API_KEY    = os.getenv("IP_API_KEY")
IP_PLATFORM   = os.getenv("IP_PLATFORM", "mancinetico")
IP_URL        = "https://api.intelipost.com.br/api/v1/tracking/add/events"

def executar_nrql(nrql):
    url = "https://api.newrelic.com/graphql"
    headers = {"API-Key": NR_API_KEY, "Content-Type": "application/json"}
    gql_query = {
        "query": f"""
        {{
          actor {{
            account(id: {int(NR_ACCOUNT_ID)}) {{
              nrql(query: "{nrql}" timeout: 360 async: false) {{
                results
              }}
            }}
          }}
        }}
        """
    }
    try:
        response = requests.post(url, json=gql_query, headers=headers)
        res_data = response.json()
        if "errors" in res_data:
            print(f"❌ Erro New Relic: {res_data['errors'][0]['message']}")
            return []
        return res_data["data"]["actor"]["account"]["nrql"]["results"]
    except Exception as e:
        print(f"❌ Erro de conexão: {e}")
        return []

def extrair_numero_nf(identificador):
    """Se for uma chave de acesso NF-e (44 dígitos), extrai o número da NF (posições 26-34)."""
    chave = identificador.strip()
    if len(chave) == 44 and chave.isdigit():
        return str(int(chave[25:34]))  # remove zeros à esquerda
    return None

def buscar_logs_por_id(identificador, client_id, dias=7, ate=None):
    numero_nf = extrair_numero_nf(identificador)
    if numero_nf:
        print(f"[INFO] Chave de acesso detectada. Número da NF extraído: {numero_nf}")

    condicoes = (
        f"request_body.invoice_key = '{identificador}' "
        f"OR request_body.order_number = '{identificador}'"
    )
    if numero_nf:
        condicoes += f" OR request_body.invoice_number = '{numero_nf}'"
    else:
        condicoes += f" OR request_body.invoice_number = '{identificador}'"

    janela = f"SINCE {dias} days ago"
    if ate:
        janela += f" UNTIL '{ate}'"

    nrql = (
        f"SELECT * FROM Log_esprinter "
        f"WHERE clientId = {client_id} "
        f"AND service_name = 'esprinter' "
        f"AND request_uri = '/api/v1/tracking/add/events' "
        f"AND ({condicoes}) "
        f"{janela} LIMIT MAX"
    )
    return executar_nrql(nrql)

def processar_logs(logs):
    headers_ip = {
        "api-key": IP_API_KEY,
        "platform": IP_PLATFORM,
        "ignore-event-rule": "true",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    for log in logs:
        try:
            payload = {k.replace("request_body.", ""): v for k, v in log.items() if k.startswith("request_body.")}

            if not payload:
                print("⚠️ Log sem dados em request_body, pulando.")
                print(f"   Campos disponíveis: {list(log.keys())}")
                continue

            # events vem como string do New Relic — converte para array
            if isinstance(payload.get("events"), str):
                payload["events"] = json.loads(payload["events"])

            # volume_number é obrigatório — usa "1" se não vier nos logs
            if not payload.get("volume_number"):
                payload["volume_number"] = "1"

            invoice = payload.get("invoice_key") or payload.get("invoice_number") or payload.get("order_number")
            msg = f"NF/Pedido: {invoice}"

            res = requests.post(IP_URL, headers=headers_ip, json=payload)
            if res.status_code in [200, 201]:
                print(f"✅ Reenviado com sucesso: {msg}")
            else:
                print(f"❌ Falha Intelipost ({msg}): {res.status_code} - {res.text}")
        except Exception as e:
            print(f"❌ Erro ao processar log: {e}")

if __name__ == "__main__":
    client_id_input = input("Digite o ID do Cliente: ")
    busca_input = input("Digite o Número do Pedido ou Chave da Nota: ")

    dias_input = input("Quantos dias atrás buscar? (padrão: 7): ").strip()
    dias = int(dias_input) if dias_input.isdigit() else 7

    ate_input = input("Buscar até quando? (YYYY-MM-DD, Enter para hoje): ").strip()
    ate = ate_input if ate_input else None

    janela_msg = f"nos últimos {dias} dias" + (f" até {ate}" if ate else "")
    print(f"\n🔍 Buscando logs para '{busca_input}' {janela_msg}...")
    logs = buscar_logs_por_id(busca_input, client_id_input, dias, ate)

    if logs:
        print(f"📦 Encontrado(s) {len(logs)} registro(s). Iniciando reprocessamento...")
        processar_logs(logs)
    else:
        print("⚠️ Nenhum log encontrado para este identificador.")
