import requests
import json
import os
from dotenv import load_dotenv

load_dotenv()

# --- CONFIGURAÇÕES ---
NR_ACCOUNT_ID = os.getenv("NR_ACCOUNT_ID")
NR_API_KEY    = os.getenv("NR_API_KEY")
IP_API_KEY    = os.getenv("IP_API_KEY")
IP_URL = "https://api.intelipost.com.br/api/v1/tracking-event/add"

def executar_nrql(nrql):
    url = "https://api.newrelic.com/graphql"
    headers = {"Api-Key": NR_API_KEY, "Content-Type": "application/json"}
    gql_query = {
        "query": "query($accountId: Int!, $nrql: Nrql!) { actor { account(id: $accountId) { nrql(query: $nrql) { results } } } }",
        "variables": {"accountId": int(NR_ACCOUNT_ID), "nrql": nrql}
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

def buscar_logs_por_id(identificador, client_id, dias=7):
    # Tenta primeiro pelos atributos indexados (mais rápido)
    nrql = (
        f"SELECT message FROM Log_esprinter "
        f"WHERE clientId = '{client_id}' "
        f"AND (invoice_key = '{identificador}' OR invoice_number = '{identificador}' OR order_number = '{identificador}') "
        f"SINCE {dias} days ago LIMIT 50"
    )
    print(f"\n[DEBUG] NRQL executada:\n{nrql}\n")
    resultados = executar_nrql(nrql)

    # Fallback: busca só pelo clientId e filtra em Python
    if not resultados:
        print("[INFO] Tentando busca por clientId com filtro em Python...")
        nrql_amplo = (
            f"SELECT message FROM Log_esprinter "
            f"WHERE clientId = '{client_id}' "
            f"SINCE {dias} days ago LIMIT 200"
        )
        todos = executar_nrql(nrql_amplo)
        resultados = [r for r in todos if identificador in r.get("message", "")]
        print(f"[INFO] Filtrados {len(resultados)} de {len(todos)} logs.\n")

    return resultados

def processar_logs(logs):
    headers_ip = {"api-key": IP_API_KEY, "Content-Type": "application/json"}
    for log in logs:
        try:
            data = json.loads(log["message"])

            if data.get("order_number"):
                msg = f"Pedido: {data['order_number']}"
            elif data.get("invoice_key"):
                msg = f"Chave NF: {data['invoice_key']}"
            else:
                print("⚠️ Log sem order_number nem invoice_key, pulando.")
                continue

            res = requests.post(IP_URL, headers=headers_ip, json=data)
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

    print(f"\n🔍 Buscando logs para '{busca_input}' nos últimos {dias} dias...")
    logs = buscar_logs_por_id(busca_input, client_id_input, dias)

    if logs:
        print(f"📦 Encontrado(s) {len(logs)} registro(s). Iniciando reprocessamento...")
        processar_logs(logs)
    else:
        print("⚠️ Nenhum log encontrado para este identificador.")
