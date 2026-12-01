# Regalos con QR

Regalos digitales que se abren escaneando un QR. Sitio estático para GitHub Pages.

## Estructura
- `index.html`: catálogo para el cliente (botón "Quiero este" abre WhatsApp).
- `plantillas/<nombre>/`: cada plantilla con su `index.html` y un `datos.json` de ejemplo.
- `pedidos/<codigo>/`: un pedido de cliente (`index.html`, `datos.json`, `fotos/`, `audio/`, `qr.png`).
- `pedidos/6-meses/`: pedido de prueba original (plantilla de amor).

## Crear un pedido nuevo (a mano, mientras llega el panel)
1. Copia una carpeta de `plantillas/` a `pedidos/<codigo-al-azar>/` (por ejemplo `k7x2m9`).
2. Edita `datos.json` con el nombre, la dedicatoria, el color y las rutas de fotos y audio.
3. Sube las fotos a `fotos/` y los audios a `audio/` dentro del pedido.
4. Genera el QR con la dirección `https://USUARIO.github.io/REPOSITORIO/pedidos/<codigo>/`.

## Campos de datos.json (plantilla flores)
titulo, para, dedicatoria, firma, colores {flor, centro}, cancion {titulo, artista, portada, audio, enlace}, nota_de_voz, fotos.
