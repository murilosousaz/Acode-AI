"""E2E da aba "Materiais" (index.html#materiais): envio de PDFs de contexto para indexação."""

from playwright.sync_api import expect

PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n"


def open_materials(page):
    page.goto("/#materiais")
    expect(page.get_by_role("heading", name="Materiais de estudo")).to_be_visible()


def pdf(name, content=PDF, mime="application/pdf"):
    return {"name": name, "mimeType": mime, "buffer": content}


def choose(page, *files):
    page.set_input_files("#file", list(files) or [pdf("Fisica_Cinematica.pdf")])


def upload_posts(mock_api):
    return [r for r in mock_api.requests if r["method"] == "POST" and r["path"] == "/api/v1/documents"]


def fill_valid(page, *files, key="secret"):
    page.fill("#key", key)
    choose(page, *files)


# ------------------------------------------------------------------ abas
def test_tabs_switch_without_reloading_and_follow_the_url(page):
    page.goto("/")
    expect(page.get_by_role("tab", name="Tutor")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#view-materiais")).to_be_hidden()
    expect(page.locator("#new-chat")).to_be_visible()

    page.get_by_role("tab", name="Materiais").click()
    expect(page.locator("#view-materiais")).to_be_visible()
    expect(page.locator("#view-tutor")).to_be_hidden()
    expect(page.locator("#new-chat")).to_be_hidden()
    assert page.url.endswith("/#materiais")
    assert page.title() == "Materiais — AcodeAI"

    page.go_back()  # botão voltar do navegador
    expect(page.locator("#view-tutor")).to_be_visible()
    expect(page.get_by_role("tab", name="Tutor")).to_have_attribute("aria-selected", "true")


def test_opening_the_materials_url_directly_shows_materials(page):
    open_materials(page)
    expect(page.locator("#view-tutor")).to_be_hidden()
    expect(page.get_by_role("tab", name="Materiais")).to_have_attribute("aria-selected", "true")


def test_tabs_work_with_the_keyboard(page):
    page.goto("/")
    page.get_by_role("tab", name="Tutor").focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#view-materiais")).to_be_visible()
    assert page.evaluate("document.activeElement.id") == "tab-materiais"
    page.keyboard.press("Home")
    expect(page.locator("#view-tutor")).to_be_visible()


def test_footer_link_and_old_admin_address_lead_to_the_tab(page):
    page.goto("/")
    page.get_by_role("link", name="Área do professor").click()
    expect(page.locator("#view-materiais")).to_be_visible()

    page.goto("/admin")  # endereço antigo: redireciona para a aba
    expect(page.get_by_role("heading", name="Materiais de estudo")).to_be_visible()


def test_a_pending_answer_survives_a_visit_to_the_materials_tab(page):
    page.goto("/")
    page.fill("#question", "O que é velocidade? #slow")
    page.click("#send")
    page.get_by_role("tab", name="Materiais").click()
    page.wait_for_timeout(300)
    page.get_by_role("tab", name="Tutor").click()
    expect(page.locator(".msg-assistant .prose").first).to_contain_text("velocidade média")


# ------------------------------------------------------------------ fila
def test_page_loads_with_subjects_in_the_bulk_selector(page):
    open_materials(page)
    assert page.locator("#bulk-subject option").count() == 9  # "Escolher…" + 8
    expect(page.locator("#queue-box")).to_be_hidden()


def test_file_name_fills_subject_and_title_per_file(page):
    open_materials(page)
    choose(page, pdf("Fisica_Cinematica.pdf"), pdf("Historia_Era_Vargas.pdf"), pdf("apostila.pdf"))
    assert page.locator(".q-item").count() == 3
    assert page.input_value("#subject-1") == "Fisica"
    assert page.input_value("#title-1") == "Fisica Cinematica"
    assert page.input_value("#subject-2") == "Historia"
    assert page.input_value("#subject-3") == ""  # matéria não reconhecida
    expect(page.locator("#queue-count")).to_contain_text("3 arquivos")
    expect(page.locator("#submit")).to_have_text("Enviar e indexar (3)")


def test_bulk_subject_applies_to_every_file_and_removing_works(page):
    open_materials(page)
    choose(page, pdf("a.pdf"), pdf("b.pdf"))
    page.select_option("#bulk-subject", "Quimica")
    assert page.input_value("#subject-1") == "Quimica"
    assert page.input_value("#subject-2") == "Quimica"

    page.get_by_role("button", name="Tirar a.pdf da lista").click()
    assert page.locator(".q-item").count() == 1
    expect(page.locator("#queue-count")).to_contain_text("1 arquivo ·")


def test_same_file_twice_and_invalid_files_are_not_added(page, mock_api):
    open_materials(page)
    choose(page, pdf("Fisica_A.pdf"))
    choose(page, pdf("Fisica_A.pdf"), pdf("notas.txt", b"texto", "text/plain"))
    assert page.locator(".q-item").count() == 1
    expect(page.locator("#rejected")).to_contain_text("2 arquivos não foram adicionados")
    expect(page.locator("#rejected")).to_contain_text("já está na lista")
    expect(page.locator("#rejected")).to_contain_text("não é um PDF")
    assert upload_posts(mock_api) == []


def test_oversized_file_is_rejected_in_the_browser(page, mock_api):
    open_materials(page)
    choose(page, pdf("Fisica_Grande.pdf", b"%PDF-" + b"0" * (26 * 1024 * 1024)))
    expect(page.locator("#rejected")).to_contain_text("25 MB")
    assert page.locator(".q-item").count() == 0
    assert upload_posts(mock_api) == []


def test_dropping_files_anywhere_on_the_tab_adds_them(page):
    open_materials(page)
    page.evaluate(
        """() => {
          const data = new DataTransfer();
          data.items.add(new File(['%PDF-1.4'], 'Biologia_Celulas.pdf', { type: 'application/pdf' }));
          const drop = new DragEvent('drop', { dataTransfer: data, bubbles: true, cancelable: true });
          document.querySelector('#queue-count').dispatchEvent(drop);
        }"""
    )
    assert page.locator(".q-item").count() == 1
    assert page.input_value("#subject-1") == "Biologia"


# ------------------------------------------------------------------ envio
def test_batch_upload_sends_each_file_with_the_key_in_the_header(page, mock_api):
    open_materials(page)
    fill_valid(page, pdf("Fisica_Cinematica.pdf"), pdf("Quimica_Ligacoes.pdf"))
    page.click("#submit")

    expect(page.locator(".result")).to_contain_text("Materiais indexados!")
    expect(page.locator(".result")).to_contain_text("2 materiais")
    expect(page.locator(".result")).to_contain_text("14 trechos")
    expect(page.locator(".q-item").first).to_contain_text("Indexado · 7 trechos")

    posts = upload_posts(mock_api)
    assert len(posts) == 2
    assert all(p["headers"]["x-api-key"] == "secret" for p in posts)
    assert all(p["headers"]["content-type"].startswith("multipart/form-data") for p in posts)
    assert mock_api.uploads == [
        {"filename": "Fisica_Cinematica.pdf", "subject": "Fisica", "title": "Fisica Cinematica"},
        {"filename": "Quimica_Ligacoes.pdf", "subject": "Quimica", "title": "Quimica Ligacoes"},
    ]

    page.get_by_role("button", name="Enviar mais materiais").click()
    assert page.locator(".q-item").count() == 0
    assert page.evaluate("document.activeElement.id") == "file"


def test_edited_title_and_subject_are_what_gets_sent(page, mock_api):
    open_materials(page)
    fill_valid(page, pdf("apostila.pdf"))
    page.select_option("#subject-1", "Geral")
    page.fill("#title-1", "Apostila de revisão")
    page.click("#submit")
    expect(page.locator(".result")).to_contain_text("“Apostila de revisão” foi dividido em 7 trechos")
    assert mock_api.uploads[0]["title"] == "Apostila de revisão"
    assert mock_api.uploads[0]["subject"] == "Geral"


def test_admin_key_is_never_stored_in_the_browser(page):
    open_materials(page)
    fill_valid(page)
    page.click("#submit")
    expect(page.locator(".result")).to_be_visible()
    stored = page.evaluate("JSON.stringify([localStorage, sessionStorage, document.cookie])")
    assert "secret" not in stored
    assert page.get_attribute("#key", "type") == "password"


def test_progress_is_shown_in_the_tab_and_the_form_is_locked_meanwhile(page):
    open_materials(page)
    fill_valid(page, pdf("Fisica_Lento.pdf"))  # o mock demora 1,5 s com "lento" no título
    page.click("#submit")
    expect(page.locator("#status")).to_contain_text("Enviando 1 de 1")
    expect(page.locator("#submit")).to_be_disabled()  # sem envio duplo
    expect(page.locator("#title-1")).to_be_disabled()
    expect(page.locator("#tab-badge")).to_be_visible()
    expect(page.locator("#stop")).to_be_visible()

    page.get_by_role("tab", name="Tutor").click()  # trocar de aba não interrompe o envio
    page.get_by_role("tab", name="Materiais").click()
    expect(page.locator(".result")).to_be_visible()
    expect(page.locator("#submit")).to_be_enabled()
    expect(page.locator("#tab-badge")).to_be_hidden()


def test_one_failing_file_does_not_stop_the_others_and_can_be_resent(page, mock_api):
    open_materials(page)
    fill_valid(page, pdf("Fisica_A.pdf"), pdf("Fisica_Falha.pdf"), pdf("Fisica_C.pdf"))
    page.click("#submit")

    expect(page.locator("#status .error-title")).to_have_text("2 indexados, 1 com problema")
    statuses = [li.get_attribute("data-status") for li in page.locator(".q-item").all()]
    assert statuses == ["done", "error", "done"]
    expect(page.locator(".q-item").nth(1).locator(".q-msg")).to_contain_text("Algo falhou no servidor")
    expect(page.locator("#submit")).to_have_text("Enviar e indexar (1)")  # só o que falhou

    page.fill("#title-2", "Fisica B corrigido")
    page.click("#submit")
    expect(page.locator(".result")).to_contain_text("Material indexado!")
    assert [u["title"] for u in mock_api.uploads] == ["Fisica A", "Fisica Falha", "Fisica C", "Fisica B corrigido"]


def test_stop_after_current_file_pauses_the_queue(page, mock_api):
    open_materials(page)
    fill_valid(page, pdf("Fisica_Lento_1.pdf"), pdf("Fisica_Lento_2.pdf"))
    page.click("#submit")
    page.click("#stop")
    expect(page.locator(".note")).to_contain_text("Envio pausado")
    expect(page.locator(".note")).to_contain_text("1 arquivo indexado; 1 continua na lista")
    assert len(mock_api.uploads) == 1
    expect(page.locator("#submit")).to_have_text("Enviar e indexar (1)")


def test_wrong_key_stops_the_queue_and_focuses_the_key_field(page, mock_api):
    open_materials(page)
    fill_valid(page, pdf("Fisica_A.pdf"), pdf("Fisica_B.pdf"), key="errada")
    page.click("#submit")
    expect(page.locator("#status .error-title")).to_have_text("Chave de administrador incorreta")
    assert page.evaluate("document.activeElement.id") == "key"
    assert len(upload_posts(mock_api)) == 1  # não insiste com o segundo arquivo
    assert [li.get_attribute("data-status") for li in page.locator(".q-item").all()] == ["error", "waiting"]


def test_missing_fields_are_caught_before_any_request(page, mock_api):
    open_materials(page)
    page.click("#submit")
    expect(page.locator(".error-hint")).to_have_text("Digite a chave de administrador.")
    page.fill("#key", "secret")
    page.click("#submit")
    expect(page.locator(".error-hint")).to_have_text("Escolha pelo menos um arquivo PDF.")

    choose(page, pdf("arquivo_qualquer.pdf"), pdf("outro.pdf"))  # matérias não reconhecidas pelo nome
    page.click("#submit")
    expect(page.locator("#status .error-hint")).to_have_text("Escolha a matéria de 2 arquivos (estão marcados na lista).")
    expect(page.locator("#subject-1")).to_have_attribute("aria-invalid", "true")
    assert page.evaluate("document.activeElement.id") == "subject-1"

    page.select_option("#bulk-subject", "Geral")
    page.fill("#title-2", "")
    page.click("#submit")
    expect(page.locator("#status .error-hint")).to_have_text("Informe o título de “outro.pdf”.")
    assert upload_posts(mock_api) == []


def test_server_side_rejections_are_explained_per_file(page):
    open_materials(page)
    fill_valid(page, pdf("Fisica_Falso.pdf", b"isto nao e um pdf de verdade"), pdf("Fisica_Escaneado.pdf", PDF + b"NOTEXT"))
    page.click("#submit")
    expect(page.locator("#status .error-title")).to_have_text("2 arquivos não foram indexados")
    expect(page.locator(".q-item").nth(0).locator(".q-msg")).to_contain_text("Isso não é um PDF")
    expect(page.locator(".q-item").nth(1).locator(".q-msg")).to_contain_text("digitalizado")


def test_missing_server_key_message_is_actionable(page):
    open_materials(page)
    fill_valid(page)
    page.route(
        "**/api/v1/documents",
        lambda route: route.fulfill(
            status=503,
            content_type="application/json",
            body='{"detail": "Endpoints administrativos desabilitados: defina ADMIN_API_KEY no servidor."}',
        ),
    )
    page.click("#submit")
    expect(page.locator("#status .error-hint")).to_contain_text("ADMIN_API_KEY")


def test_materials_tab_fits_a_phone_without_sideways_scroll(phone):
    open_materials(phone)
    fill_valid(phone, pdf("Fisica_Um_Nome_De_Arquivo_Bem_Comprido_Para_Testar_Quebra.pdf"), pdf("Quimica_B.pdf"))
    assert phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
