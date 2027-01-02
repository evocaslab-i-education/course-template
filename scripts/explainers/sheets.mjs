import { esc, head, home, langs, link, save, squeeze, src, switcher, t } from './lib.mjs'
const NO = ['No', 'Ні', 'Нет'], LOSE = ['Lose work?', 'Щось пропаде?', 'Что-то пропадёт?']
const RESCUE = ['When something went wrong: five that rescue', 'Коли щось пішло не так: п’ять команд для порятунку', 'Когда что-то пошло не так: пять команд для спасения']
/** groups: [title, rows]; row: [goal, command, what it changes, risk?]; risk is a text that says when work is lost. */
const sheet = (file, title, intro, groups, rescue, sources, only) => {
  const line = (r, cls = '') => `<tr${cls}><td>${t(r[0])}</td><td><code>${esc(r[1]).replace(/\n/g, '<br>')}</code></td><td>${t(r[2])}</td>` +
    `<td><b class="lab">${t(LOSE)} </b>${r[3] ? (/^No\b/.test(r[3][0]) ? t(r[3]) : `<b class="y">${t(r[3])}</b>`) : t(NO)}</td></tr>`
  const group = (g, rows, cls) => `<tbody><tr class="g"><th colspan="4" scope="colgroup">${t(g)}</th></tr>${rows.map((r) => line(r, cls)).join('')}</tbody>\n`
  const body = `<body><header>${home}<h1>${t(title)}</h1>${langs}</header><p>${t(intro)}</p><table><thead><tr>` +
    [['I want to', 'Я хочу', 'Я хочу'], ['Command', 'Команда', 'Команда'], ['What it changes', 'Що змінює', 'Что меняет'], LOSE].map((h) => `<th scope="col">${t(h)}</th>`).join('') +
    `</tr></thead>\n${groups.map(([g, rows]) => group(g, rows)).join('')}${group(RESCUE, rescue, ' class="r"')}</table>`
  const html = head(title, src('base.css') + src('sheet.css').replace('td:last-child:before{content:attr(data-t) ": ";color:var(--muted);font-weight:400}', '')) + squeeze(body) +
    `<footer>${only ? `<p>${t(only)}</p>` : ''}<p>${t(['* not in our courses yet. Checked 2026-12-27:', '* ще немає в наших курсах. Звірено 27.12.2026:', '* пока нет в наших курсах. Сверено 27.12.2026:'])} ${sources}</p></footer>`
  console.log(file, save(file, html, switcher))
}
const nothing = ['Nothing, it only shows', 'Нічого, лише показує', 'Ничего, только показывает']

sheet('sheet-git.html', ['Git: what I want to do', 'Git: що я хочу зробити', 'Git: что я хочу сделать'],
  ['What is in a commit can almost always be found again. What Git never got (no `add`, no commit), it cannot return. So: `git status` first. The index is what `git add` chose; `origin` is the server you cloned from.', 'Те, що є в коміті, майже завжди можна знайти. Того, чого Git не отримував (ні `add`, ні коміту), він не поверне. Тож спершу `git status`. Індекс – те, що обрав `git add`; `origin` – сервер, з якого клоновано.', 'То, что есть в коммите, почти всегда можно найти. То, чего Git не получал (ни `add`, ни коммита), он не вернёт. Поэтому сначала `git status`. Индекс – то, что выбрал `git add`; `origin` – сервер, с которого клонировано.'], [
  [['Look', 'Подивитися', 'Посмотреть'], [
    [['See where I am', 'Побачити, де я', 'Увидеть, где я'], 'git status', nothing],
    [['See what I changed', 'Побачити свої зміни', 'Увидеть свои изменения'], 'git diff\ngit diff --staged', ['Nothing: not staged / staged. New files: `git status`', 'Нічого: поза індексом / в індексі. Нові файли: `git status`', 'Ничего: вне индекса / в индексе. Новые файлы: `git status`']],
    [['See the history', 'Побачити історію', 'Увидеть историю'], 'git log --oneline --graph', nothing],
  ]],
  [['Save', 'Зберегти', 'Сохранить'], [
    [['Choose what goes into the commit', 'Обрати, що ввійде в коміт', 'Выбрать, что войдёт в коммит'], 'git add <file>\ngit add -p', ['The index; `-p` asks about each part', 'Індекс; `-p` питає про кожну частину', 'Индекс; `-p` спрашивает о каждой части']],
    [['Unstage a file', 'Прибрати файл з індексу', 'Убрать файл из индекса'], 'git restore --staged <file>', ['The index; the file stays as it is', 'Індекс; файл лишається як є', 'Индекс; файл остаётся как есть'], ['No, if you did not edit after git add', 'Ні, якщо після git add не було правок', 'Нет, если после git add не было правок']],
    [['Save the state', 'Зберегти стан', 'Сохранить состояние'], 'git commit -m "Add tea"', ['One new commit; the branch moves to it', 'Новий коміт; гілка переходить на нього', 'Новый коммит; ветка переходит на него']],
    [['Correct the last commit', 'Виправити останній коміт', 'Исправить последний коммит'], 'git commit --amend', ['A new commit takes its place. Only before a push', 'Новий коміт стає на його місце. Лише до push', 'Новый коммит встаёт на его место. Только до push']],
  ]],
  [['Work on a branch', 'Працювати в гілці', 'Работать в ветке'], [
    [['Start a branch', 'Почати гілку', 'Начать ветку'], 'git switch -c <name>', ['One new name; you are on it', 'Нове ім’я; ви на ньому', 'Новое имя; вы на нём']],
    [['Go to a branch', 'Перейти в гілку', 'Перейти в ветку'], 'git switch <name>', ['Your files; refuses if it would overwrite edits', 'Ваші файли; не перемкне, якщо це затерло б правки', 'Ваши файлы; не переключит, если это затёрло бы правки'], ['Rarely: only an ignored file (.env) can be overwritten', 'Зрідка: може затерти лише ігнорований файл (.env)', 'Редко: может затереть только игнорируемый файл (.env)']],
    [['Bring a branch in', 'Влити гілку', 'Влить ветку'], 'git merge <name>', ['The current branch gets its commits', 'Поточна гілка отримує її коміти', 'Текущая ветка получает её коммиты'], ['Rarely: only an ignored file (.env) can be overwritten', 'Зрідка: може затерти лише ігнорований файл (.env)', 'Редко: может затереть только игнорируемый файл (.env)']],
    [['Remove a merged branch', 'Прибрати влиту гілку', 'Убрать влитую ветку'], 'git branch -d <name>', ['Removes the name. Git refuses if the branch is not pushed. With no server copy, it refuses if the branch is not merged', 'Ім’я. Git не видалить гілку, якщо її не надіслано на сервер; без копії на сервері – якщо її не влито', 'Имя. Git не удалит ветку, если она не отправлена на сервер; без копии на сервере – если она не слита']],
  ]],
  [['Share', 'Поділитися', 'Поделиться'], [
    [['Send my commits', 'Надіслати свої коміти', 'Отправить свои коммиты'], 'git push', ['The branch on the server. First time: `-u origin <name>`', 'Гілка на сервері. Уперше: `-u origin <ім’я>`', 'Ветка на сервере. Впервые: `-u origin <имя>`']],
    [['See what others sent', 'Побачити чужі коміти', 'Увидеть чужие коммиты'], 'git fetch', ['Only the copies like `origin/main`', 'Лише копії на зразок `origin/main`', 'Только копии вроде `origin/main`']],
    [['Take it into my branch', 'Узяти їх у свою гілку', 'Взять их в свою ветку'], 'git pull', ['`fetch`, then moves your branch forward. If both have new commits: `git pull --no-rebase`', '`fetch`, потім рухає вашу гілку вперед. Якщо нові коміти є з обох боків: `git pull --no-rebase`', '`fetch`, затем двигает вашу ветку вперёд. Если новые коммиты есть с обеих сторон: `git pull --no-rebase`'], ['Rarely: only an ignored file (.env) can be overwritten', 'Зрідка: може затерти лише ігнорований файл (.env)', 'Редко: может затереть только игнорируемый файл (.env)']],
  ]],
  [['Undo', 'Скасувати', 'Отменить'], [
    [['Undo a commit others have', 'Скасувати коміт, який є в інших', 'Отменить коммит, который есть у других'], 'git revert <id>', ['A new commit with the opposite change', 'Новий коміт зі зворотною зміною', 'Новый коммит с обратным изменением']],
    [['Throw away edits in a file', 'Відкинути правки у файлі', 'Отбросить правки в файле'], 'git restore <file>', ['The file, back to the index', 'Файл, до стану індексу', 'Файл, к состоянию индекса'], ['Yes: those edits', 'Так: ці правки', 'Да: эти правки']],
    [['Go back to a commit', 'Повернутися до коміту', 'Вернуться к коммиту'], 'git reset --hard <id>', ['The branch name, the index and the files', 'Ім’я гілки, індекс і файли', 'Имя ветки, индекс и файлы'], ['Yes: edits and staged files; sometimes new files too', 'Так: правки й файли в індексі; інколи й нові файли', 'Да: правки и файлы в индексе; иногда и новые файлы']],
    [['Delete a branch not merged', 'Видалити невлиту гілку', 'Удалить невлитую ветку'], 'git branch -D <name>', ['The name; reflog may still find the commits', 'Ім’я; коміти ще може знайти reflog', 'Имя; коммиты ещё может найти reflog'], ['Yes, in time', 'Так, згодом', 'Да, со временем']],
    [['Force a push', 'Примусовий push', 'Принудительный push'], 'git push --force', ['Replaces the branch on the server. Ask first', 'Замінює гілку на сервері. Спершу спитайте', 'Заменяет ветку на сервере. Сначала спросите'], ['Yes: commits of others', 'Так: чужі коміти', 'Да: чужие коммиты']],
  ]]], [
  [['Find a lost commit', 'Знайти загублений коміт', 'Найти потерянный коммит'], 'git reflog', nothing],
  [['Give it a name again', 'Знову дати йому ім’я', 'Снова дать ему имя'], 'git branch rescued <id>', ['One new name on that commit', 'Нове ім’я на тому коміті', 'Новое имя на том коммите']],
  [['Get out of a merge', 'Вийти зі злиття', 'Выйти из слияния'], 'git merge --abort', ['Back to before the merge. Commit your edits before merging', 'Назад, до злиття. Перед злиттям зробіть коміт', 'Назад, до слияния. Перед слиянием сделайте коммит'], ['Only edits made in the merge', 'Лише правки під час злиття', 'Только правки во время слияния']],
  [['Put edits aside, bring them back *', 'Відкласти правки й повернути *', 'Отложить правки и вернуть *'], 'git stash -u\ngit stash pop', ['Files go back to the commit; `pop` returns the edits', 'Файли – як у коміті; `pop` повертає правки', 'Файлы – как в коммите; `pop` возвращает правки'], ['Rarely: only a staged version that differs from the file', 'Зрідка: лише версія в індексі, якщо вона інша, ніж файл', 'Редко: только версия в индексе, если она отличается от файла']],
  [['Take one file from an old commit *', 'Узяти файл зі старого коміту *', 'Взять файл из старого коммита *'], 'git restore --source=<id> <file>', ['That file only', 'Лише цей файл', 'Только этот файл'], ['Yes: edits in that file', 'Так: правки в цьому файлі', 'Да: правки в этом файле']],
], [link('git-scm.com/docs', 'https://git-scm.com/docs'), 'git 2.53'].join(', '))

sheet('sheet-sql.html', ['SQL: what I want to do', 'SQL: що я хочу зробити', 'SQL: что я хочу сделать'],
  ['`SELECT` changes nothing. Before every `UPDATE` and `DELETE`: `BEGIN`, and a `SELECT` with the same `WHERE`. A table has rows and columns; `NULL` means “not known”.', '`SELECT` нічого не змінює. Перед кожним `UPDATE` і `DELETE`: `BEGIN` і `SELECT` з тим самим `WHERE`. У таблиці є рядки й стовпці; `NULL` означає «невідомо».', '`SELECT` ничего не меняет. Перед каждым `UPDATE` и `DELETE`: `BEGIN` и `SELECT` с тем же `WHERE`. В таблице есть строки и столбцы; `NULL` значит «неизвестно».'], [
  [['Read data', 'Прочитати дані', 'Прочитать данные'], [
    [['See some rows', 'Побачити кілька рядків', 'Увидеть несколько строк'], 'SELECT title, price FROM books\nORDER BY price LIMIT 5;', ['Nothing. Without `ORDER BY` no order is promised', 'Нічого. Без `ORDER BY` порядок не гарантовано', 'Ничего. Без `ORDER BY` порядок не гарантирован']],
    [['Find by a condition', 'Знайти за умовою', 'Найти по условию'], "… WHERE price < 300\n… WHERE title LIKE 'The%'", nothing],
    [['Find empty values', 'Знайти порожні значення', 'Найти пустые значения'], '… WHERE year IS NULL', ['Nothing. `= NULL` never finds a row', 'Нічого. `= NULL` ніколи не знайде рядка', 'Ничего. `= NULL` никогда не найдёт строку']],
    [['Count by group', 'Порахувати за групами', 'Посчитать по группам'], 'SELECT author_id, count(*)\nFROM books GROUP BY author_id;', nothing],
    [['Show another value for NULL', 'Показати щось замість NULL', 'Показать что-то вместо NULL'], 'coalesce(year, 0)', nothing],
  ]],
  [['Join tables', 'Поєднати таблиці', 'Соединить таблицы'], [
    [['Only the pairs that fit', 'Лише пари, що підходять', 'Только подходящие пары'], '… FROM books JOIN authors\nON books.author_id = authors.id', ['Nothing. Rows without a pair are left out', 'Нічого. Рядки без пари пропущено', 'Ничего. Строки без пары пропущены']],
    [['All rows of the left table too', 'І всі рядки лівої таблиці', 'И все строки левой таблицы'], '… FROM authors LEFT JOIN books\nON books.author_id = authors.id', ['Nothing. No pair: `NULL` on the right', 'Нічого. Немає пари: праворуч `NULL`', 'Ничего. Нет пары: справа `NULL`']],
  ]],
  [['Change data', 'Змінити дані', 'Изменить данные'], [
    [['Add a row', 'Додати рядок', 'Добавить строку'], "INSERT INTO books (title, price)\nVALUES ('Kobzar', 250);", ['One new row', 'Один новий рядок', 'Одна новая строка']],
    [['Correct rows', 'Виправити рядки', 'Исправить строки'], 'UPDATE books SET price = 260\nWHERE id = 7;', ['Every row that fits. No `WHERE`: all rows', 'Усі рядки за умовою. Без `WHERE`: усі', 'Все строки по условию. Без `WHERE`: все'], ['Yes: the old values', 'Так: старі значення', 'Да: старые значения']],
    [['Delete rows', 'Видалити рядки', 'Удалить строки'], 'DELETE FROM books\nWHERE id = 7;', ['Every row that fits. No `WHERE`: all rows', 'Усі рядки за умовою. Без `WHERE`: усі', 'Все строки по условию. Без `WHERE`: все'], ['Yes: the rows', 'Так: рядки', 'Да: строки']],
    [['Keep the change', 'Зафіксувати зміни', 'Зафиксировать изменения'], 'COMMIT;', ['All since `BEGIN` is saved', 'Усе після `BEGIN` збережено', 'Всё после `BEGIN` сохранено'], ['No way back after it', 'Далі вороття немає', 'Дальше пути назад нет']],
  ]],
  [['Change the tables', 'Змінити таблиці', 'Изменить таблицы'], [
    [['Make a table', 'Створити таблицю', 'Создать таблицу'], 'CREATE TABLE authors (\nid INTEGER PRIMARY KEY, name TEXT);', ['One new empty table', 'Нова порожня таблиця', 'Новая пустая таблица']],
    [['Add a column', 'Додати стовпець', 'Добавить столбец'], 'ALTER TABLE books\nADD COLUMN year INTEGER;', ['The table; old rows get `NULL`', 'Таблиця; старі рядки отримують `NULL`', 'Таблица; старые строки получают `NULL`']],
    [['Make a search faster', 'Прискорити пошук', 'Ускорить поиск'], 'CREATE INDEX books_price\nON books (price);', ['An index; writing gets a little slower', 'Індекс; запис стає трохи повільнішим', 'Индекс; запись становится чуть медленнее']],
    [['See if the index is used', 'Перевірити, чи використовується індекс', 'Проверить, используется ли индекс'], 'EXPLAIN QUERY PLAN SELECT …', ['Nothing. Look for the index name. `SEARCH` reads a part, `SCAN` reads all', 'Нічого. Шукайте ім’я індексу. `SEARCH` читає частину, `SCAN` – усе', 'Ничего. Ищите имя индекса. `SEARCH` читает часть, `SCAN` – всё']],
    [['Check links between tables', 'Перевіряти зв’язки таблиць', 'Проверять связи таблиц'], 'PRAGMA foreign_keys = ON;', ['This connection only (SQLite). Run it before `BEGIN`. Inside a transaction it has no effect', 'Лише це з’єднання (SQLite). Виконайте до `BEGIN`: усередині транзакції не діє', 'Только это соединение (SQLite). Выполните до `BEGIN`: внутри транзакции не действует']],
  ]]], [
  [['See what I am about to change', 'Побачити, що саме зміню', 'Увидеть, что именно изменю'], 'SELECT * FROM books WHERE id = 7;', ['Nothing. Then use the same `WHERE`', 'Нічого. Далі той самий `WHERE`', 'Ничего. Дальше тот же `WHERE`']],
  [['Take a change back', 'Скасувати зміну', 'Отменить изменение'], 'BEGIN;\n…\nROLLBACK;', ['All since `BEGIN` is undone; useless after `COMMIT`', 'Скасовано все після `BEGIN`; після `COMMIT` не допоможе', 'Отменено всё после `BEGIN`; после `COMMIT` не поможет'], ['Only what came after BEGIN', 'Лише те, що після BEGIN', 'Только то, что после BEGIN']],
  [['Copy a table first *', 'Спершу скопіювати таблицю *', 'Сначала скопировать таблицу *'], 'CREATE TABLE books_copy AS\nSELECT * FROM books;', ['A second table: the rows, without keys and indexes', 'Друга таблиця: рядки, без ключів та індексів', 'Вторая таблица: строки, без ключей и индексов']],
  [['Bring deleted rows back from it', 'Повернути з неї видалені рядки', 'Вернуть из неё удалённые строки'], 'INSERT INTO books\nSELECT * FROM books_copy\nWHERE id NOT IN (SELECT id FROM books);', ['Adds only the rows that are missing; changed rows stay changed', 'Додає лише рядки, яких бракує; змінені лишаються зміненими', 'Добавляет только недостающие строки; изменённые остаются изменёнными']],
  [['Copy the whole database *', 'Скопіювати всю базу *', 'Скопировать всю базу *'], "VACUUM INTO 'copy.db';", ['One new file (SQLite)', 'Один новий файл (SQLite)', 'Один новый файл (SQLite)']],
], [link('sqlite.org/lang.html', 'https://www.sqlite.org/lang.html'), 'SQLite 3.53'].join(', '),
  ['For SQLite. PostgreSQL differs in `INSERT` without `id`, `LIKE`, where `NULL` sorts, and `EXPLAIN`', 'Для SQLite. У PostgreSQL інакше працюють `INSERT` без `id`, `LIKE`, `EXPLAIN` і сортування `NULL`', 'Для SQLite. В PostgreSQL иначе работают `INSERT` без `id`, `LIKE`, `EXPLAIN` и сортировка `NULL`'])

sheet('sheet-docker.html', ['Docker: what I want to do', 'Docker: що я хочу зробити', 'Docker: что я хочу сделать'],
  ['A container can be thrown away; what it wrote inside goes with it. Data that must live is kept in a volume or in your folder. An image is what a build makes; a container runs from it; a volume is storage that outlives containers.', 'Контейнер можна викинути; те, що він записав усередині, зникне з ним. Дані, які мають жити, тримають у томі або у вашій теці. Образ – результат збирання; контейнер запускається з нього; том – сховище, що переживає контейнери.', 'Контейнер можно выбросить; то, что он записал внутри, исчезнет с ним. Данные, которые должны жить, держат в томе или в вашей папке. Образ – результат сборки; контейнер запускается из него; том – хранилище, которое переживает контейнеры.'], [
  [['Run', 'Запустити', 'Запустить'], [
    [['Try something once', 'Спробувати один раз', 'Попробовать один раз'], 'docker run --rm <image>', ['A container that is removed when it ends', 'Контейнер, який зникне після завершення', 'Контейнер, который исчезнет после завершения'], ['Yes: files written inside', 'Так: файли, записані всередині', 'Да: файлы, записанные внутри']],
    [['Start a service', 'Запустити сервіс', 'Запустить сервис'], 'docker run -d --name web \\\n-p 127.0.0.1:8080:80 <image>', ['A container in the background, open to this computer only', 'Контейнер у фоні, доступний лише з цього комп’ютера', 'Контейнер в фоне, доступный только с этого компьютера']],
    [['Give it my folder', 'Дати йому мою теку', 'Дать ему мою папку'], 'docker run -v "$PWD":/app:ro <image>', ['Nothing with `:ro`. Without it the container can change your files', 'З `:ro` нічого. Без нього контейнер може змінювати ваші файли', 'С `:ro` ничего. Без него контейнер может менять ваши файлы'], ['Without :ro it can', 'Так, якщо без :ro', 'Да, если без :ro']],
  ]],
  [['Look', 'Подивитися', 'Посмотреть'], [
    [['See what runs', 'Побачити, що працює', 'Увидеть, что работает'], 'docker ps', nothing],
    [['Look inside', 'Зазирнути всередину', 'Заглянуть внутрь'], 'docker exec -it web sh', ['Nothing, until you change files there', 'Нічого, доки ви не зміните там файли', 'Ничего, пока вы не измените там файлы']],
    [['See the settings', 'Побачити налаштування', 'Увидеть настройки'], 'docker inspect web', nothing],
    [['See memory and processor', 'Побачити пам’ять і процесор', 'Увидеть память и процессор'], 'docker stats', nothing],
  ]],
  [['Build', 'Зібрати', 'Собрать'], [
    [['Make an image', 'Створити образ', 'Создать образ'], 'docker build -t menu:1 .', ['The name `menu:1` points to the new image', 'Ім’я `menu:1` вказує на новий образ', 'Имя `menu:1` указывает на новый образ']],
    [['See images and their layers', 'Побачити образи та шари', 'Увидеть образы и слои'], 'docker image ls\ndocker history menu:1', nothing],
    [['Remove an image', 'Видалити образ', 'Удалить образ'], 'docker image rm menu:1', ['The image; it can be built or pulled again', 'Образ; його можна зібрати чи завантажити знову', 'Образ; его можно собрать или скачать снова']],
  ]],
  [['Several services (Compose)', 'Кілька сервісів (Compose)', 'Несколько сервисов (Compose)'], [
    [['Start or update all', 'Запустити чи оновити все', 'Запустить или обновить всё'], 'docker compose up -d --build', ['Builds; replaces changed containers, volumes stay', 'Збирає; замінює змінені контейнери, томи лишаються', 'Собирает; заменяет изменённые контейнеры, тома остаются'], ['Only files outside volumes', 'Лише файли поза томами', 'Только файлы вне томов']],
    [['See state and messages', 'Побачити стан і повідомлення', 'Увидеть состояние и сообщения'], 'docker compose ps -a\ndocker compose logs <service>', nothing],
    [['Check the file', 'Перевірити файл', 'Проверить файл'], 'docker compose config', ['Nothing. Shows secrets from `.env` too', 'Нічого. Показує й секрети з `.env`', 'Ничего. Показывает и секреты из `.env`']],
    [['Stop and tidy up', 'Зупинити й прибрати', 'Остановить и убрать'], 'docker compose down', ['Containers and networks go, named volumes stay', 'Контейнери й мережі зникають, іменовані томи лишаються', 'Контейнеры и сети исчезают, именованные тома остаются'], ['Yes: all outside named volumes and your folders', 'Так: усе поза іменованими томами й вашими теками', 'Да: всё вне именованных томов и ваших папок']],
    [['Start from nothing', 'Почати з нуля', 'Начать с нуля'], 'docker compose down --volumes', ['The volumes go too: the database is empty', 'Томи теж зникають: база порожня', 'Тома тоже исчезают: база пуста'], ['Yes: all data in volumes. Your folder stays', 'Так: усі дані в томах. Ваша тека лишається', 'Да: все данные в томах. Ваша папка остаётся']],
  ]],
  [['Stop', 'Зупинити', 'Остановить'], [
    [['Stop a container', 'Зупинити контейнер', 'Остановить контейнер'], 'docker stop web', ['It ends; its files stay', 'Він завершується; файли лишаються', 'Он завершается; файлы остаются'], ['No, unless it was started with `--rm`', 'Ні, якщо запущено без `--rm`', 'Нет, если запущен без `--rm`']],
    [['Remove a container', 'Видалити контейнер', 'Удалить контейнер'], 'docker rm web', ['The container and its files; named volumes stay', 'Контейнер і його файли; іменовані томи лишаються', 'Контейнер и его файлы; именованные тома остаются'], ['Yes: files written inside', 'Так: файли, записані всередині', 'Да: файлы, записанные внутри']],
    [['Free disk space', 'Звільнити диск', 'Освободить диск'], 'docker system prune', ['Removes many unused things at once. Do not use it yet; remove things by name', 'Багато невикористаного одразу. Поки не вживайте: видаляйте за іменем', 'Многое неиспользуемое сразу. Пока не применяйте: удаляйте по имени'], ['Yes', 'Так', 'Да']],
  ]]], [
  [['Find a container that ended', 'Знайти контейнер, що завершився', 'Найти завершившийся контейнер'], 'docker ps -a', ['Nothing. Shows the exit code', 'Нічого. Показує код завершення', 'Ничего. Показывает код завершения']],
  [['See why it ended', 'Побачити, чому завершився', 'Увидеть, почему завершился'], 'docker logs web', ['Nothing. Works after it ended', 'Нічого. Працює й після завершення', 'Ничего. Работает и после завершения']],
  [['Start it again, with its files *', 'Запустити знову, з його файлами *', 'Запустить снова, с его файлами *'], 'docker start web', ['The same container runs again', 'Той самий контейнер працює знову', 'Тот же контейнер работает снова']],
  [['Get a file out before removing *', 'Дістати файл перед видаленням *', 'Достать файл перед удалением *'], 'docker cp web:/app/data.db .', ['One file in your folder; also from a stopped container', 'Файл у вашій теці; зокрема із зупиненого контейнера', 'Файл в вашей папке; и из остановленного контейнера'], ['Only a file of the same name here', 'Лише файл з таким іменем тут', 'Только файл с таким именем здесь']],
  [['See if the volume still exists', 'Перевірити, чи том ще існує', 'Проверить, существует ли ещё том'], 'docker volume ls', ['Nothing. A name does not prove that data is inside', 'Нічого. Ім’я не доводить, що дані всередині', 'Ничего. Имя не доказывает, что данные внутри']],
], link('docs.docker.com/reference/cli', 'https://docs.docker.com/reference/cli/docker/'))
