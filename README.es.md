<div align="center">

<img src="src/nodus/ui/icons/logo.svg" width="88" alt="Logo de Nodus">

# Nodus

**Tus finanzas, en tu computadora.**

Finanzas personales con el diseño de una app moderna y la privacidad de un archivo que es solo tuyo.<br>
Sin nube, sin cuentas, sin suscripciones, en Windows y Linux.

[English](README.md) · **Español**

[![Última versión](https://img.shields.io/github/v/release/germanricco/Nodus?label=versi%C3%B3n)](https://github.com/germanricco/Nodus/releases/latest)
[![Licencia MIT](https://img.shields.io/github/license/germanricco/Nodus?label=licencia)](LICENSE)

<a href="https://github.com/germanricco/Nodus/releases/latest"><img src="https://img.shields.io/badge/Descargar-Windows%2010%20%7C%2011-0078D4?style=for-the-badge" alt="Descargar para Windows 10 y 11"></a>
<a href="https://github.com/germanricco/Nodus/releases/latest"><img src="https://img.shields.io/badge/Descargar-Linux%20x86__64-E95420?style=for-the-badge" alt="Descargar para Linux x86_64"></a>

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-full-dark.png">
  <img src="docs/images/dashboard-full-light.png" alt="El Inicio de Nodus: patrimonio neto, próximos pagos, gastos por categoría y presupuestos">
</picture>

> Nodus está en español y en inglés: el idioma se elige en Ajustes, y los montos y las fechas se escriben como en cada idioma.

## Por qué Nodus

Las aplicaciones de finanzas personales que se ven bien suelen vivir en la nube: piden crear una cuenta, cobran una suscripción y guardan tu historial financiero en servidores ajenos. Las que funcionan en tu computadora, en cambio, muchas veces parecen de otra época. Nodus busca el punto medio que faltaba: una interfaz cuidada y fluida que corre entera en tu máquina, con todos tus datos en un único archivo que puedes copiar, respaldar o mover cuando quieras.

Nació para quien lleva sus cuentas en pesos y en dólares. Cada cuenta tiene su moneda, las compras de dólares guardan lo que salió y lo que entró, y el patrimonio neto se ve en las dos monedas con la cotización que elijas: MEP, blue u oficial. *Nodus* significa «nodo» en latín, el punto donde las líneas se cruzan, y esa es la idea: tu computadora es el único lugar donde tus datos financieros se encuentran.

## Qué puedes hacer

### Ver tu situación de un vistazo
El Inicio, la primera página, responde las preguntas de siempre: cuánto tienes, cómo vienes y en qué se fue el dinero. Muestra la evolución de tu patrimonio neto, tus próximos pagos, el flujo de caja mes a mes y tus presupuestos, y al final los gastos por categoría, cada uno con una barra y el porcentaje de su parte, y comparado con el período anterior. Eliges el período (este mes, los últimos 3, 6 o 12 meses, el año o cualquier rango de fechas) y un clic en una categoría abre su página. Toda fila que lleva a otra página termina en «›», y basta un clic. Si alguien mira tu pantalla, el ojo de la barra superior oculta tus saldos y tu patrimonio neto, y el panel lateral se contrae a sus íconos cuando quieres más espacio.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img src="docs/images/dashboard-light.png" alt="El Inicio: patrimonio neto, próximos pagos y últimas transacciones">
</picture>

La primera vez, después de tu primera cuenta, Nodus te ofrece un recorrido guiado de un minuto que señala cada parte de la ventana; puedes volver a verlo desde Ajustes. Para lo demás, F1 o el «?» de la barra superior abren la Ayuda al costado de la ventana, en el tema de la página donde estás: respuestas cercanas sobre para qué sirve cada parte y cómo se usa, desde las cuotas y los reembolsos hasta las metas y las copias, con la página de la que habla iluminada en el panel lateral, y todos los atajos de teclado, agrupados según dónde funcionan: Ctrl+K lleva a cualquier página, cuenta o categoría escribiendo unas letras de su nombre, Ctrl+N anota una transacción desde cualquier página, Ctrl+F busca, Ctrl+1 a Ctrl+9 saltan a las páginas de la barra lateral, Alt+← vuelve a la página anterior, como en un navegador, y Ctrl+H oculta los montos. Nodus se usa entero con el teclado: Tab llega a cada botón y a cada fila de una lista, Enter la abre y la tecla Menú despliega su «⋯». Cada botón que solo muestra un ícono dice qué hace a un lector de pantalla, y todo lo que se toca mide al menos 24 píxeles, como pide la norma de accesibilidad WCAG.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/tour-dark.png">
  <img src="docs/images/tour-light.png" alt="El recorrido guiado señalando «Agregar transacción», con el resto de la ventana oscurecido">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/help-dark.png">
  <img src="docs/images/help-light.png" alt="La Ayuda abierta al costado de la ventana en el tema de metas de ahorro, con Metas resaltada en el panel lateral">
</picture>

### Llevar tus cuentas en pesos y en dólares
Registras cada lugar donde tienes dinero, sea el banco, el efectivo, una billetera virtual como Mercado Pago, los ahorros en dólares o una tarjeta, y los saldos se calculan siempre a partir de los movimientos. Las ordenas arrastrándolas, y el panel lateral sigue ese orden. Para que muchas cuentas no se vuelvan un lío, las juntas en grupos como Bancos, Billeteras o Ahorro e inversiones, arrastrando cada cuenta a la tarjeta de su grupo: cada grupo muestra cuánto suma, y en el panel lateral se pliega hasta quedar en ese total. Cuando compras dólares, Nodus guarda los dos montos y te muestra la cotización que realmente obtuviste. También puedes tener euros y pesos chilenos, para un viaje o unos ahorros afuera, y se suman a tu patrimonio neto como todo lo demás. Las cotizaciones del día pueden llegar solas, el dólar que elijas y el euro y el peso chileno oficiales, o las cargas a mano. Los ahorros y las inversiones crecen solos, con intereses o precios: anotas cuánto vale hoy una, como lo muestra su app, y Nodus guarda la diferencia como rendimiento, que mueve tu saldo y tu patrimonio neto sin contar como ingreso. Un clic en una cuenta abre su página: cuánto entró y salió este mes y cómo cambió su saldo, cuánto rindió una inversión o cuánto le queda por pagar en cuotas a una tarjeta, los pagos recurrentes que salen de ella, su saldo en los últimos meses o en toda su vida, y todos sus movimientos. Y si manejas una cuenta que no es tuya, como una compartida con otras personas o la de alguien que te pidió llevarla, la marcas «No sumar a mi patrimonio»: la sigues llevando al día, pero su saldo y sus movimientos quedan fuera de tu patrimonio, tus totales, tus presupuestos y tus análisis, y lo que pones en ella baja tu patrimonio sin contar como gasto.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/accounts-dark.png">
  <img src="docs/images/accounts-light.png" alt="Cuentas en pesos y en dólares con el patrimonio neto y el rendimiento de una inversión">
</picture>

### Registrar y encontrar tus movimientos
Un mismo formulario sirve para gastos, ingresos y transferencias, y ya trae la última cuenta que usaste, con su saldo de hoy y cómo queda con lo que anotas, para compararlo con el de tu banco. Un monto también puede ser una cuenta, como 36000/3 para dividir una cena, y debajo ves el resultado mientras escribes. Para anotar varios seguidos, como los comprobantes de un día, «Guardar y agregar otra» (Ctrl+Enter) guarda y deja el formulario listo para el siguiente, con la misma cuenta y la misma fecha. Cada movimiento se lee en el orden en que se piensa: a quién le pagaste y qué fue, de qué categoría, y cuánto, con la inicial en el color de su categoría para encontrarlo de un vistazo y las fechas, categorías y montos siempre en la misma columna. En Transacciones, en orden de fecha, los movimientos se agrupan por día bajo «Hoy», «Ayer» o la fecha, con lo que dejó ese día en pesos. La lista se ordena con un clic en el título de una columna y se filtra por período, cuenta, categoría, beneficiario, etiqueta, tipo o texto; arriba dice qué estás viendo y cuánto entró y salió, y lo que ves se exporta a un archivo que se abre en Excel. Cada lista de filtros termina con un atajo para editar sus cuentas, categorías, beneficiarios o etiquetas. Cada fila de Nodus tiene un menú «⋯», que también se abre con el clic derecho, con todo lo que puedes hacer con ella, como «Duplicar» un movimiento para anotar de nuevo lo que se repite, con la fecha de hoy (Ctrl+K también ofrece «Repetir el último gasto»); marca varias transacciones para cambiarles de una vez la categoría, el beneficiario, la nota o las etiquetas, o para eliminarlas juntas, y varios beneficiarios o etiquetas para unirlos o eliminarlos. Lo que haces se confirma con un aviso breve abajo a la derecha, y lo que cambia muchos datos de un clic, como una edición en grupo, unir, omitir o pagar un cargo, se puede deshacer desde ese aviso o con Ctrl+Z. Eliminar sigue preguntando antes, y un formulario con cambios te pregunta antes de cerrarse sin guardar.

La página Categorías muestra cuánto sumó cada categoría en el período que elijas, de la más grande a la más chica, con una barra y el porcentaje de lo que pesa en tus gastos o tus ingresos. Cada categoría forma un grupo con sus subcategorías, que se pliega con un clic, y un doble clic abre su página: cuánto sumó en el último año, este mes y en promedio, una barra por mes dividida por subcategoría y todos sus movimientos. Dos categorías que son lo mismo se unen en una, y el aviso ofrece deshacerlo.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/transactions-dark.png">
  <img src="docs/images/transactions-light.png" alt="La lista de movimientos con sus filtros y lo que suma arriba">
</picture>

### Saber a quién va tu dinero
Cada gasto o ingreso puede decir a quién le pagaste o quién te pagó: el supermercado, la empresa de luz, tu empleador. Un clic en el campo muestra los que más usas últimamente, y unas letras bastan para elegir uno o escribir un nombre nuevo para sumarlo: las sugerencias ponen primero los que más usas y los de la categoría que ya elegiste. Después, Nodus completa la categoría que sueles usar con él. La página Beneficiarios separa a quienes les pagas de quienes te pagan, y muestra cada uno con su inicial en el color de su categoría habitual, para encontrarlo de un vistazo, y cuántos movimientos y cuánto dinero fue o vino de él en el período que elijas, así que una pregunta como «¿cuánto gasto en el supermercado?» se responde con un clic; un doble clic abre la página de cada uno, con lo que sumó en los últimos doce meses, una barra por mes y todos sus movimientos. Los repetidos, como «Coto» y «Coto Online», se pueden unir en uno.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/payees-dark.png">
  <img src="docs/images/payees-light.png" alt="La página de beneficiarios con los movimientos y el total de cada uno">
</picture>

### Agrupar lo que va junto
Un viaje mezcla pasajes, hotel y comidas; un trabajo aparte trae ingresos y los gastos que lo acompañan. Las etiquetas agrupan movimientos de distintas categorías: escribes unas letras en el formulario para elegir una, o un nombre nuevo para crearla, y cada movimiento lleva las que necesite. La página Etiquetas muestra cuántos movimientos y cuánto dinero suma cada una, y cada etiqueta tiene su página con una barra por mes y todos sus movimientos; la lista de movimientos se filtra por etiqueta y Análisis también reparte tus gastos por etiqueta. Puedes renombrarlas, cambiarles el color, unirlas o borrarlas sin perder ningún movimiento. Etiquetas y categorías aceptan cualquier color: además de las muestras de siempre, el «+» abre un círculo cromático, que también acepta un código hexadecimal.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/tags-dark.png">
  <img src="docs/images/tags-light.png" alt="La página de etiquetas con los movimientos y el total de cada una">
</picture>

### Contar los reembolsos como lo que son
Cuando un comercio te devuelve dinero o un amigo te paga su parte, vinculas ese ingreso con el gasto que devuelve. Nodus lo cuenta entonces como un gasto menor, en la categoría del gasto original y en el mes en que volvió el dinero, en lugar de como un ingreso, así que tus presupuestos, el Inicio y Análisis muestran lo que realmente gastaste. La lista marca los dos lados y, al editar el gasto, ves cuánto te devolvieron.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/transaction-dialog-refund-dark.png">
  <img src="docs/images/transaction-dialog-refund-light.png" alt="Un ingreso vinculado como reembolso de un gasto">
</picture>

### No olvidarte de lo que pagas todos los meses
Anotas el alquiler, los servicios o las suscripciones una sola vez, y Nodus te muestra cuánto suman por mes, qué vence pronto y qué está atrasado. Pagar uno toma dos clics: el gasto queda registrado y el cargo pasa a su próxima fecha. Si ya sabes que viene, «Ya lo vi» calla su aviso hasta el día anterior al vencimiento. Una suscripción con precio fijo en dólares puede pagarse desde una cuenta en pesos: Nodus estima los pesos con la cotización de tu último pago, impuestos de la tarjeta incluidos, y tú anotas lo que realmente salió.

Las compras en cuotas son igual de simples. Al anotar un gasto, dices que se paga en seis cuotas y si el monto es el total o lo que vale cada una: Nodus anota todas las cuotas en sus fechas, cada una se descuenta de la cuenta el día que le toca, y Recurrentes muestra cuántas pagaste, la próxima y cuánto se llevan las cuotas cada mes. Cualquier cuota abre la compra entera para cambiarla, adelantar lo que falta o eliminarla.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/recurring-dark.png">
  <img src="docs/images/recurring-light.png" alt="Los cargos recurrentes con sus próximas fechas y el total mensual">
</picture>

### Ponerle un límite a lo que gastas
Defines un presupuesto mensual para las categorías que quieres cuidar, y la página responde primero lo que importa: cuánto te queda entre todos, cuánto es por día hasta fin de mes y una barra del mes con la marca de hoy. Debajo te avisa si un presupuesto se pasó y cuánto gastaste en categorías sin límite, y cada fila dice cuánto llevas y cuánto te queda. La barra se pone amarilla cuando gastas más rápido de lo que avanza el mes y roja cuando te pasas, a tiempo para frenar. Para elegir el límite, Nodus te sugiere tu promedio de los últimos meses.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/budgets-dark.png">
  <img src="docs/images/budgets-light.png" alt="Presupuestos mensuales con lo gastado y lo que queda">
</picture>

### Ahorrar para algo
Un viaje, un fondo de emergencia, una notebook nueva: una meta apunta el saldo de tus cuentas de ahorro hacia un monto, con fecha si quieres. Eliges qué cuentas cuentan y qué parte de cada una, así una misma cuenta de ahorro sirve a varias metas; al marcar una, te propone la parte que alcanza para el objetivo, y antes de guardar el formulario te dice cuánto aporta cada cuenta hoy y cuánto apartar por mes. Después, cada meta es una tarjeta con cuánto lleva frente al objetivo, su estado y una oración que te dice si a tu ritmo llegas a tiempo y, si no, cuánto hace falta por mes; un clic abre su página, con cómo creció mes a mes. Primero ves las que piden atención, como las atrasadas, y al final las que ya alcanzaste; las archivadas quedan aparte y puedes plegarlas. Las metas nunca mueven dinero: crecen solas cuando pasas plata a sus cuentas. Cuando llegas, la campana te avisa.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/goals-dark.png">
  <img src="docs/images/goals-light.png" alt="Metas de ahorro con su avance y si el ritmo llega a tiempo">
</picture>

### Mirar el año completo
La página Análisis toma distancia: por defecto, los últimos doce meses. Tendencias muestra tus gastos, ingresos o ahorro mes a mes, apilados por categoría y frente a tu promedio mensual, junto con en qué se fue el dinero por categoría, por beneficiario y por etiqueta. Flujo de caja pone lado a lado ingresos, gastos, ahorro y tasa de ahorro con los del período anterior, y Patrimonio neto sigue cómo creció lo que tienes, fin de mes tras fin de mes, en pesos o en dólares. Un clic en una barra te lleva a los movimientos de ese mes, y uno en una categoría, un beneficiario o una etiqueta abre su página.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/analysis-trends-dark.png">
  <img src="docs/images/analysis-trends-light.png" alt="Análisis: gastos mes a mes, por categoría, beneficiario y etiqueta">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/analysis-cash-flow-dark.png">
  <img src="docs/images/analysis-cash-flow-light.png" alt="Flujo de caja: ingresos, gastos y ahorro de cada mes, comparados con el año anterior">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/analysis-net-worth-dark.png">
  <img src="docs/images/analysis-net-worth-light.png" alt="Patrimonio neto: cuánto tienes al cierre de cada mes, por moneda">
</picture>

### Enterarte de lo importante
Una campana junta lo que merece tu atención: un pago que vence, un presupuesto excedido, una cotización vieja o una versión nueva para instalar. Su número cuenta solo lo que todavía no miraste, marcado con un punto, y un clic en cada aviso te lleva adonde está el problema. Además, cada día Nodus guarda una copia de seguridad de tus datos y conserva copias de hasta medio año atrás, así que un error que notas tarde todavía tiene arreglo; antes de restaurar una desde Ajustes, revisa la copia entera. Pasar a otra computadora lleva una sola copia: la bienvenida ofrece «Traer mis datos de otra computadora» y todo vuelve tal como estaba. Como esas copias quedan en el mismo disco, a fin de mes te recuerda guardar una fuera de la computadora, en un pendrive o en Drive, para que tus datos sobrevivan aunque la PC se pierda. Todo funciona en tema claro u oscuro, y si el movimiento en pantalla te molesta, «Reducir animaciones» en Ajustes hace que los gráficos y las cifras cambien de una vez (arranca como lo tengas en Windows).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/notifications-dark.png">
  <img src="docs/images/notifications-light.png" alt="El panel de notificaciones">
</picture>

## Tus datos son tuyos

Todo vive en un archivo de tu computadora, `nodus.db`, con las copias al lado, en la carpeta `backups`. En Windows están en `%APPDATA%\Nodus`, y en Linux, en `~/.local/share/Nodus`. Nodus guarda las 3 copias más recientes, una por cada una de las 4 semanas anteriores y una por cada uno de los 6 meses anteriores, más una que hace antes de borrar algo grande, como una cuenta. Actualizar Nodus, desinstalarlo o borrar el AppImage no toca tus datos, y Nodus se abre una sola vez sobre el archivo: abrirlo de nuevo trae al frente la ventana que ya tenías, así dos ventanas nunca escriben a la vez en el mismo archivo. Si ese archivo llegara a dañarse, por un corte de luz o un disco que falla, al abrirse Nodus te ofrece traer tus datos de vuelta desde la última copia sana y guarda aparte el archivo dañado. «Revisar datos», en Ajustes, busca lo que no cumple las reglas de Nodus, como una transferencia incompleta o dos cuentas con el mismo nombre, y te dice cómo arreglarlo, sin cambiar nada. Y si el archivo viene de una versión más nueva de Nodus, no lo abre, para no dañarlo, y te ofrece descargar esa versión. La aplicación solo se conecta a internet para dos cosas, y puedes desactivar las dos: ver en GitHub si hay una versión nueva, sin enviar ningún dato tuyo (la versión nueva solo se descarga cuando tocas «Actualizar»), y traer las cotizaciones de [DolarApi](https://dolarapi.com) si elegiste una fuente automática.

Para encontrar errores, Nodus lleva un registro breve en la carpeta `logs`, junto a tus datos, con lo que hizo y lo que falló, pero nunca montos, nombres ni notas. Nunca sale de tu computadora por su cuenta. Si algo falla, Nodus te lo dice y ofrece «Enviar reporte», que abre el formulario de comentarios con el error ya escrito; lo lees en el navegador y decides si enviarlo.

## Descargar e instalar

Nodus funciona en **Windows 10 y 11 de 64 bits** y en **Linux de 64 bits**.

### Windows

1. Descarga `Nodus-Setup-<versión>.exe` desde la [última versión publicada](https://github.com/germanricco/Nodus/releases/latest).
2. Ábrelo y sigue el asistente. Se instala solo para tu usuario, sin permisos de administrador, y queda en el menú Inicio.
3. Si Windows muestra «Windows protegió tu PC», haz clic en «Más información» y luego en «Ejecutar de todas formas». Aparece porque el instalador no tiene una firma comercial, que tiene un costo anual. Cada instalador se compila automáticamente en GitHub a partir del código de este repositorio.

### Linux

Nodus viene como AppImage, un solo archivo que se abre sin instalar nada en casi cualquier distribución de 2022 en adelante, como Ubuntu 22.04, Debian 12 o Fedora 36 y posteriores. Se probó en Ubuntu 24.04 con GNOME.

1. Descarga `Nodus-<versión>-x86_64.AppImage` desde la [última versión publicada](https://github.com/germanricco/Nodus/releases/latest) y guárdalo donde quieras, por ejemplo en una carpeta `Aplicaciones` dentro de tu carpeta personal.
2. Permite que se ejecute como programa: en sus Propiedades, activa «Ejecutable como programa», o corre `chmod +x Nodus-*.AppImage` en una terminal.
3. Ábrelo con doble clic. Desde ahí, Nodus aparece en el menú de aplicaciones, con su ícono en el dock. Si no abre, puede que a tu sistema le falte FUSE, que usan los AppImage: instala el paquete `fuse3` de tu distribución.

Para actualizar, toca «Actualizar» cuando Nodus avise que hay una versión nueva: la descarga, comprueba que llegó entera, la instala sin preguntas y se vuelve a abrir, con tus datos intactos. En Linux, el AppImage nuevo ocupa el lugar del anterior, con el mismo nombre. (Si vienes de la 1.1.0 o anterior, instala la 1.2.0 encima una vez; desde ahí, alcanza con un clic.) Antes de instalar, Nodus te cuenta qué trae cada versión, y después de actualizar te muestra una vez qué cambió; la historia completa está en [CHANGELOG.md](CHANGELOG.md). Si quieres que te espere abierto cada mañana, activa «Abrir Nodus al iniciar Windows» en Ajustes, o «Abrir Nodus al iniciar sesión» en Linux; en Windows, al desinstalarlo, esa opción se quita sola.

## Hoja de ruta

Nodus crece por versiones pequeñas y estables. La **v1.0**, la primera estable, incluye cuentas, transacciones, cotización del dólar, rendimiento de inversiones, la página de inicio, cargos recurrentes, presupuestos, beneficiarios, etiquetas, reembolsos, análisis, copias de seguridad y exportación. La **v1.1** sumó euros y pesos chilenos, billeteras virtuales, cuentas en el orden que quieras, cualquier color para categorías y etiquetas, abrir con Windows, enviar comentarios desde la aplicación y un resumen de las novedades después de cada actualización. La **v1.3** trajo actualizar con un clic, un menú en cada fila, selección de varias filas a la vez, una página para cada cuenta, beneficiario y etiqueta, y una interfaz más ordenada. La **v1.4** sumó compras en cuotas, cuánto de la variación del patrimonio se debe a la cotización, errores debajo del campo que los causa y sugerencias de beneficiario que ponen primero los que más usas. La **v1.5** hizo la interfaz más cómoda de leer: todo texto se lee sobre su fondo en los dos temas, los rótulos más chicos crecieron, las listas vacías hablan todas igual y «Reducir animaciones» deja quietos los gráficos y las cifras. La **v1.6** sumó metas de ahorro, grupos de cuentas que se pliegan en el panel lateral, una página más completa para cada cuenta y un recordatorio a fin de mes para guardar una copia fuera de la computadora. La **v1.7** ayuda a empezar: una lista de primeros pasos en el Inicio, un recorrido guiado por la ventana y una ayuda al costado, que se abre con F1 en el tema de la página donde estás. La **v1.8** te cuenta con un aviso breve lo que acaba de pasar y deja deshacer lo que cambia muchos datos de un clic, también con Ctrl+Z; los formularios preguntan antes de descartar lo que escribiste y, con el teclado, un anillo muestra dónde estás. La **v1.9** hace a Nodus más sólido: te avisa cuando algo falla y lleva un registro para saber por qué, te ofrece traer tus datos desde una copia si el archivo se daña, se abre una sola vez, lee los montos sin adivinar, guarda copias de hasta medio año atrás y revisa una copia entera antes de restaurarla. La **v1.10** habla inglés además de español, a elección en Ajustes, con los montos, las fechas y el CSV exportado como se escriben en cada idioma. La **v1.11** lleva Nodus a Linux como AppImage, que se actualiza solo, y le da una letra propia que se ve igual en cualquier computadora. La **v1.12** pone primero la respuesta de cada página, en su cifra más grande; los presupuestos dicen cuánto queda por día, las categorías tienen su propia página, las metas se ven como tarjetas, el formulario de una transacción hace cuentas y muestra el saldo de la cuenta, y Nodus se usa entero con el teclado, con una paleta de comandos. Por ahora, Nodus está en mantenimiento: las próximas versiones traen arreglos, más solidez y detalles de la interfaz, sin funciones nuevas.

## Tecnología

Nodus está escrito en **Python**. La interfaz usa **PySide6**, la versión oficial de Qt para Python, que da aplicaciones nativas y rápidas sin cargar un navegador. Los datos se guardan en **SQLite**, una base de datos de un solo archivo que no necesita servidor. El instalador de Windows se arma con PyInstaller e Inno Setup, y el AppImage de Linux, con PyInstaller y appimagetool.

## Contribuir

Las ideas y los reportes de errores son bienvenidos en [Issues](https://github.com/germanricco/Nodus/issues), o directo desde la aplicación con el globo de diálogo de la barra superior, que abre un formulario corto sin pedir cuenta. Para ejecutar Nodus desde el código, correr las pruebas o compilar el instalador, mira [CONTRIBUTING.md](CONTRIBUTING.md).

## Apoyar

Nodus es gratis y lo va a seguir siendo. Si te ayuda a ordenar tus finanzas y quieres devolver algo, puedes [invitarme un cafecito](https://cafecito.app/germanricco), también desde Ajustes en la aplicación.

## Agradecimientos

Las funciones y el diseño de Nodus se inspiran en [MoneyMatter](https://github.com/letehaha/moneymatter), una aplicación web de finanzas personales de código abierto. Nodus no reutiliza su código: reimplementa sus ideas para una aplicación de escritorio local.

## Licencia

Nodus es software libre bajo la [licencia MIT](LICENSE).

Hecho por [German Ricco](https://github.com/germanricco).
