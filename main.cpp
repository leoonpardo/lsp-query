#include <gtkmm.h>
#include <fstream>
#include <nlohmann/json.hpp>
#include <iostream>
#include <filesystem>

namespace fs = std::filesystem;
using json = nlohmann::json;

class git_ui : public Gtk::Window {
public:
    git_ui() {
        init_root_from_clipboard();
        set_title("Git Net");
        set_default_size(350, 50);

        add(main_layout);
        name_mode.set_markup("<b>Modo 1:</b> Git Init (Espacio para ejecutar)");
        inp_text_a.set_placeholder_text("Escribe aquí...");

        main_layout.pack_start(name_mode, Gtk::PACK_SHRINK);
        main_layout.pack_start(inp_text_a, Gtk::PACK_SHRINK);

        // CONECTAR EVENTO DE TECLADO
        add_events(Gdk::KEY_PRESS_MASK);
        inp_text_a.signal_key_press_event().connect(sigc::mem_fun(*this, &git_ui::atajos_teclado));

        show_all_children();
    }

protected:
    Gtk::Box main_layout{Gtk::ORIENTATION_VERTICAL};
    int mode = 1;
    Gtk::Label name_mode;
    Gtk::Entry inp_text_a;
    std::string m_current_root = ".";
    std::string name_rama = "main"; // Cambiado a main por estándar

    void init_root_from_clipboard() {
        auto clipboard = Gtk::Clipboard::get(GDK_SELECTION_CLIPBOARD);
        // Nota: wait_for_text es sincrónico
        Glib::ustring text = clipboard->wait_for_text();
        if (!text.empty()) {
            fs::path p(text.c_str());
            if (fs::exists(p) && fs::is_directory(p)) {
                m_current_root = p.string();
                return;
            }
        }
        m_current_root = fs::current_path().string();
    }

    void run(const std::string& cmd, const std::string& dir) {
        std::string full = "cd \"" + dir + "\" && " + cmd; // /d es para Windows si cambias de disco
        std::cout << "Ejecutando: " << full << std::endl;
        system(full.c_str());
    }

    bool atajos_teclado(GdkEventKey* event) {
        if (event->keyval == GDK_KEY_space) {
            hide();
            return true;
        }

        if (event->keyval == GDK_KEY_Tab) {
            std::string ruta_json = m_current_root + "/data_git.json";
            if (mode == 1) {
                run("git init", m_current_root);
                name_mode.set_markup("<b>Modo 2:</b> Agregar Remote (desde JSON)");
                mode = 2;
            } 
            else if (mode == 2) {
                std::ifstream archivo(ruta_json);
                if (archivo.is_open()) {
                    json datos;
                    archivo >> datos;
                    if (datos.contains("path_url")) {
                        std::string url = datos["path_url"];
                        run("git remote add origin " + url, m_current_root);
                        name_mode.set_markup("<b>Modo 3:</b> Nombre de Rama");
                        mode = 3;
                    }
                } else {
                    name_mode.set_text("Error: data_git.json no encontrado");
                }
            }
            else if (mode == 3) {
                if (!inp_text_a.get_text().empty()) name_rama = inp_text_a.get_text();
                run("git checkout -b " + name_rama, m_current_root);
                name_mode.set_markup("<b>Modo 4:</b> Git Add (Archivos del JSON)");
                mode = 4;
            }
            else if (mode == 4) {
                std::ifstream archivo(ruta_json);
                if (archivo.is_open()) {
                    json datos;
                    archivo >> datos;
                    if (datos.contains("file_path") && datos["file_path"].is_array()) {
                        for (const auto& file : datos["file_path"]) {
                            run("git add \"" + file.get<std::string>() + "\"", m_current_root);
                        }
                    }
                }
                name_mode.set_markup("<b>Modo 5:</b> Commit");
                mode = 5;
            }
            else if (mode == 5) {
                run("git commit -m \"Update by GitNet\"", m_current_root);
                name_mode.set_markup("<b>Modo 6:</b> Push");
                mode = 6;
            }
            else if (mode == 6) {
                run("git push -u origin " + name_rama, m_current_root);
                name_mode.set_markup("<b>¡Éxito!</b>");
                mode = 7;
            }
            
            inp_text_a.set_text("");
            return true;
        }
        return false;
    }
};

int main(int argc, char* argv[]) {
    auto app = Gtk::Application::create(argc, argv, "org.gtkmm.git_ui");
    git_ui window;
    return app->run(window);
}
