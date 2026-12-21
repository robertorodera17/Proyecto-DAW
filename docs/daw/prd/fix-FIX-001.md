# Fix FIX-001: Cambiar el texto del botón "Guardar" por "Aceptar" en el alta de movimientos

- **Bug**: el botón que envía el formulario de alta de movimientos dice "Guardar", y el usuario pidió que diga "Aceptar".
- **Change**: app/templates/movimientos/alta.html:56: el texto del `<button type="submit">` pasa de "Guardar" a "Aceptar"; no cambia nada más.
- **Regression test**: `test_boton_de_envio_dice_aceptar` en `tests/test_alta_movimientos.py`: pide el formulario de alta y exige un botón submit con el texto "Aceptar" y ninguno con "Guardar" (falla ANTES, pasa DESPUÉS).
- **Risk**: ninguno. Es solo el texto visible: el botón sigue siendo `type="submit"` y no cambian ni la ruta, ni los campos, ni la validación, ni el CSRF. Ningún PRD nombra ese texto (RF-09 se refiere al botón "Agregar movimiento" de la grilla, que todavía no existe).
