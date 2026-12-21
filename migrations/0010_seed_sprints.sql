WITH beer_names(name) AS (
    VALUES
        ('Guinness Draught'),
        ('Pilsner Urquell'),
        ('Sierra Nevada Pale Ale'),
        ('Chimay Blue'),
        ('Duvel'),
        ('Saison Dupont'),
        ('Hoegaarden White'),
        ('Orval'),
        ('Westmalle Tripel'),
        ('Weihenstephaner Hefeweissbier'),
        ('Spaten Oktoberfest')
),
shuffled_beers AS (
    SELECT name, row_number() OVER (ORDER BY random())::integer - 1 AS number
    FROM beer_names
)
INSERT INTO sprints (name, start_date, state, project_id)
SELECT
    shuffled_beers.name,
    sprint.start_date,
    CASE
        WHEN sprint.start_date + 13 < CURRENT_DATE THEN 'closed'
        WHEN sprint.start_date <= CURRENT_DATE THEN 'active'
        ELSE 'New'
    END,
    projects.id
FROM shuffled_beers
CROSS JOIN LATERAL (
    SELECT DATE '2026-11-03' + shuffled_beers.number * 14 AS start_date
) AS sprint
JOIN projects ON projects.name COLLATE "C" = 'Python rest api'
WHERE sprint.start_date <= DATE '2027-03-31';
