"""Testes automatizados para os serviços, utilitários, rotas HTML e API REST do Turno em Python."""

from __future__ import annotations

import http.cookiejar
import json
import os
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import uvicorn

# Configura base temporária antes de importar módulos que leem config
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["TURNO_DB_PATH"] = str(Path(_TMP_DIR.name) / "test_turno.db")
os.environ["TURNO_SECRET_KEY"] = "test-secret-key-for-unit-tests-only"

import main as app_main  # noqa: E402
from turno import services, utils  # noqa: E402
from turno.database import init_db  # noqa: E402


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestUtils(unittest.TestCase):
    def test_format_date_and_hours(self):
        self.assertEqual(utils.format_date("2026-12-30"), "30/12/2026")
        self.assertEqual(utils.calcular_horas("09:00", "17:00"), "8h")
        self.assertEqual(utils.calcular_horas("09:00", "17:30"), "8h30min")
        # Turno noturno que atravessa a meia-noite
        self.assertEqual(utils.calcular_horas("22:00", "04:00"), "6h")
        self.assertEqual(utils.calcular_horas_decimal("22:00", "04:30"), 6.5)

    def test_get_monday_sunday_fix(self):
        sunday = date(2026, 12, 27)  # domingo
        self.assertEqual(sunday.weekday(), 6)
        self.assertEqual(utils.get_monday(sunday), date(2026, 12, 21))
        week = utils.get_week_dates(sunday)
        self.assertEqual(len(week), 7)
        self.assertEqual(week[0], date(2026, 12, 21))
        self.assertEqual(week[6], date(2026, 12, 27))

    def test_delay_and_time_add(self):
        self.assertEqual(utils.add_minutes_to_time("09:00", 25), "09:25")
        self.assertEqual(utils.add_minutes_to_time("23:50", 20), "00:10")
        self.assertEqual(utils.calcular_atraso_minutos("09:00", "09:20"), 20)
        self.assertEqual(utils.calcular_atraso_minutos("09:00", "08:55"), 0)


class TestServicesAndHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(seed_demo=True)
        cls.port = _free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        config = uvicorn.Config(app_main.app, host="127.0.0.1", port=cls.port, log_level="error")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(50):
            try:
                urllib.request.urlopen(f"{cls.base_url}/", timeout=1)
                break
            except Exception:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        _TMP_DIR.cleanup()

    def _new_client(self):
        jar = http.cookiejar.CookieJar()
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar)), urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar), _NoRedirect
        )

    def test_auth_and_demo_users(self):
        gerente = services.authenticate_user("gerente@turno.com", "gerente123")
        self.assertIsNotNone(gerente)
        self.assertEqual(gerente["tipo"], "gerente")
        self.assertNotIn("senha", gerente)

        joao = services.authenticate_user("joao@turno.com", "func123")
        self.assertIsNotNone(joao)
        self.assertEqual(joao["tipo"], "funcionario")

        self.assertIsNone(services.authenticate_user("joao@turno.com", "errada"))

    def test_full_shift_swap_absence_delay_workflow(self):
        today = (date.today() + timedelta(days=10)).isoformat()
        turno = services.create_turno(
            funcionario_id="user-joao",
            data=today,
            hora_inicio="09:00",
            hora_fim="17:00",
            tipo="manha",
            observacoes="Teste unitário",
        )
        self.assertEqual(turno["status"], "agendado")

        # Solicitar troca (João -> Ana)
        troca = services.create_troca(
            turno_id=turno["id"],
            solicitante_id="user-joao",
            substituto_id="user-ana",
            motivo="Teste de troca",
        )
        self.assertEqual(troca["status"], "pendente")

        # Aprovar troca -> turno passa para Ana
        aprovada = services.update_troca_status(troca["id"], "aprovada")
        self.assertEqual(aprovada["status"], "aprovada")
        updated_turno = services.get_turno_by_id(turno["id"])
        self.assertEqual(updated_turno["funcionario_id"], "user-ana")

        # Marcar atraso e verificar horas trabalhadas
        res_atraso = services.marcar_atraso(turno["id"], 20)
        self.assertEqual(res_atraso["turno"]["status"], "atraso")
        self.assertEqual(res_atraso["horas"]["hora_entrada"], "09:20")
        self.assertEqual(res_atraso["horas"]["atraso_minutos"], 20)

        # Registrar horas dentro do limite (<= 15 min) -> concluido
        res_horas = services.registrar_horas(turno["id"], "09:10", "17:10")
        self.assertEqual(res_horas["turno"]["status"], "concluido")
        self.assertEqual(res_horas["horas"]["total_horas"], 8.0)

        # Marcar falta
        res_falta = services.marcar_falta(turno["id"])
        self.assertEqual(res_falta["status"], "falta")

        # Relatórios
        rel_faltas = services.gerar_relatorio_faltas("user-ana", today, today)
        self.assertEqual(rel_faltas["total"], 1)
        rel_atrasos = services.gerar_relatorio_atrasos("user-ana", today, today)
        self.assertGreaterEqual(rel_atrasos["total"], 1)

        # Limpeza
        self.assertTrue(services.delete_turno(turno["id"]))

    def test_weekly_batch_creation(self):
        next_monday = utils.get_monday(date.today() + timedelta(days=28)).isoformat()
        criados = services.create_turnos_semana(next_monday)
        self.assertEqual(len(criados), 5)
        for t in criados:
            self.assertEqual(t["hora_inicio"], "09:00")
            self.assertEqual(t["hora_fim"], "17:00")
            self.assertEqual(t["tipo"], "manha")
            services.delete_turno(t["id"])

    def test_http_pages_and_api_rbac(self):
        # Sem auth: API devolve 401
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"{self.base_url}/api/turnos")
        self.assertEqual(ctx.exception.code, 401)

        # Login página HTML como gerente
        opener, no_redir = self._new_client()
        data = urllib.parse.urlencode({"email": "gerente@turno.com", "senha": "gerente123"}).encode()
        req = urllib.request.Request(f"{self.base_url}/login", data=data, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as redir:
            no_redir.open(req)
        self.assertEqual(redir.exception.code, 303)
        self.assertEqual(redir.exception.headers["Location"], "/gerente")

        # Dashboard gerente renderiza corretamente
        html_ger = opener.open(f"{self.base_url}/gerente?page=resumo").read().decode("utf-8")
        self.assertIn("Turnos Esta Semana", html_ger)
        self.assertIn("Gerente Turno", html_ger)

        # Calendário + modal de notificações
        html_cal = opener.open(f"{self.base_url}/gerente?page=turnos&notif=1").read().decode("utf-8")
        self.assertIn("Calendário de Turnos", html_cal)
        self.assertIn('id="notificationsModal" class="modal active"', html_cal)

        # API JSON autenticada como gerente
        resp = json.loads(opener.open(f"{self.base_url}/api/relatorios?periodo=mes").read().decode("utf-8"))
        self.assertIn("total_horas", resp)
        self.assertIn("relatorio_atrasos", resp)

        # Login como funcionário e verificar RBAC (bloqueio em rota de gerente)
        emp_opener, _ = self._new_client()
        emp_data = urllib.parse.urlencode({"email": "joao@turno.com", "senha": "func123"}).encode()
        emp_opener.open(urllib.request.Request(f"{self.base_url}/login", data=emp_data, method="POST"))

        html_emp = emp_opener.open(f"{self.base_url}/funcionario?page=solicitar-troca").read().decode("utf-8")
        self.assertIn("Solicitar Troca de Turno", html_emp)
        self.assertIn("João Silva", html_emp)

        with self.assertRaises(urllib.error.HTTPError) as forb:
            emp_opener.open(f"{self.base_url}/api/relatorios")
        self.assertEqual(forb.exception.code, 403)

        # CSS estático servido corretamente
        css = opener.open(f"{self.base_url}/static/style.css").read().decode("utf-8")
        self.assertIn("--primary-color: #2563eb;", css)


if __name__ == "__main__":
    unittest.main()
