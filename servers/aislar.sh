# Parte común de los wrappers: qué variables recibe el becario y qué ve del sistema.
# Se carga con source. Cada wrapper declara solo lo que necesita su agente.

CORRAL_VIBE_KEY="$HOME/.config/corral/vibe.env"

# allow_env <nombres que añade el usuario, separados por :> <patrón propio del agente>...
# En la terminal del usuario puede haber claves de otros servicios, y en las variables
# CORRAL_* las de otra gallina: solo quedan las de esta lista.
# Se dejan de exportar, no se borran: el usuario puede tener una con el nombre de alguna
# de las que usan estos scripts, como MODEL.
allow_env() {
    local _extra="$1" _name _pattern
    shift
    for _name in $(compgen -e); do
        case ":$_extra:" in *":$_name:"*) continue ;; esac
        case "$_name" in
            PATH|HOME|USER|LOGNAME|SHELL|TERM|TZ|LANG|LANGUAGE|LC_*|PWD|JAVA_HOME) continue ;;
            HTTP_PROXY|HTTPS_PROXY|NO_PROXY|http_proxy|https_proxy|no_proxy) continue ;;
        esac
        for _pattern in "$@"; do
            # shellcheck disable=SC2053  # es un patrón, no un texto literal
            if [[ "$_name" == $_pattern ]]; then continue 2; fi
        done
        export -n "$_name"
    done
}

# El encargo parte de un sistema vacío y solo ve lo que se nombra aquí: los programas y la
# configuración del sistema, en solo lectura, y carpetas personales y temporales vacías.
# Tampoco ve los procesos, la memoria compartida ni las sesiones de otros. La red queda abierta.
BOX=()

see() { if [ -e "$1" ]; then BOX+=(--ro-bind "$1" "$1"); fi; }

# box_start <consejo si bwrap no funciona>
box_start() {
    bwrap --unshare-pid --unshare-ipc --ro-bind / / --proc /proc true || {
        echo "bwrap no funciona y sin él no hay aislamiento. $1" >&2
        exit 1
    }
    BOX=(bwrap --die-with-parent --unshare-pid --unshare-ipc --ro-bind /usr /usr --ro-bind /etc /etc)
    local dir
    # Suelen ser enlaces a /usr
    for dir in /bin /sbin /lib /lib32 /lib64 /libx32; do
        if [ -L "$dir" ]; then BOX+=(--symlink "$(readlink "$dir")" "$dir"); else see "$dir"; fi
    done
    BOX+=(--dev /dev --proc /proc)
    for dir in /tmp /var/tmp /run "$HOME"; do BOX+=(--tmpfs "$dir"); done
    # Resolución de nombres: resolv.conf suele apuntar dentro de /run
    see "$(dirname "$(readlink -f /etc/resolv.conf)")"
    # Intérpretes que usan los entornos creados con uv
    see "$HOME/.local/share/uv/python"
}

# box_end <rutas que añade el usuario, separadas por :>
box_end() {
    local path work extra
    IFS=: read -ra extra <<<"$1"
    for path in ${extra[@]+"${extra[@]}"}; do see "$path"; done
    work="$(pwd -P)"
    # La raíz se cierra al final, cuando ya están creadas todas las carpetas
    BOX+=(--bind "$work" "$work" --remount-ro / --chdir "$work")
}
