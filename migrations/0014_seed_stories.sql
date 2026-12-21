WITH RECURSIVE
active_sprint AS (
    SELECT id, start_date FROM sprints WHERE state = 'active'
),
targets AS (
    SELECT
        sprints.id,
        sprints.project_id,
        CASE
            WHEN active_sprint.id = sprints.id THEN 'Development'
            WHEN active_sprint.id IS NULL THEN
                CASE WHEN sprints.state = 'closed' THEN 'Closed' ELSE 'New' END
            WHEN sprints.start_date < active_sprint.start_date THEN 'Closed'
            ELSE 'New'
        END AS story_status
    FROM sprints
    LEFT JOIN active_sprint ON TRUE
    WHERE NOT EXISTS (
        SELECT 1 FROM stories WHERE stories.sprint_id = sprints.id
    )
),
generated AS (
    SELECT id, project_id, story_status, 50 AS remaining, 0 AS sequence, NULL::integer AS points
    FROM targets
    UNION ALL
    SELECT
        generated.id,
        generated.project_id,
        generated.story_status,
        generated.remaining - chosen.points,
        generated.sequence + 1,
        chosen.points
    FROM generated
    CROSS JOIN LATERAL (
        SELECT allowed.points
        FROM (VALUES (1), (2), (3), (5), (8), (13), (20)) AS allowed(points)
        WHERE allowed.points <= generated.remaining
        ORDER BY random()
        LIMIT 1
    ) AS chosen
    WHERE generated.remaining > 0
),
ideas(number, title, description) AS (
    VALUES
        (1, 'Validate project input', 'Validate project names and descriptions before saving.'),
        (2, 'Document API errors', 'Describe common error responses in the API documentation.'),
        (3, 'Improve task filtering', 'Allow tasks to be filtered by their completion status.'),
        (4, 'Test database migrations', 'Verify migrations on a newly created database.'),
        (5, 'Handle duplicate projects', 'Return a clear conflict when a project name already exists.'),
        (6, 'Document local setup', 'Explain how to configure and run the application locally.'),
        (7, 'Validate story points', 'Reject story estimates outside the supported point values.'),
        (8, 'Test project deletion', 'Verify that projects with assigned records cannot be deleted.'),
        (9, 'Improve sprint scheduling', 'Check that sprint dates cover the intended two-week period.'),
        (10, 'Support sprint assignment', 'Associate a story with a sprint from the same project.'),
        (11, 'Add response examples', 'Provide example responses for common API operations.'),
        (12, 'Test request validation', 'Cover invalid request bodies and missing required fields.'),
        (13, 'Review transaction handling', 'Ensure database changes are committed or rolled back together.'),
        (14, 'Improve project listing', 'Make project listings easier to navigate as data grows.'),
        (15, 'Verify task updates', 'Check that task changes are persisted and returned correctly.')
),
selected AS MATERIALIZED (
    SELECT generated.*, floor(random() * 15)::integer + 1 AS idea_number
    FROM generated
    WHERE sequence > 0
)
INSERT INTO stories (name, description, status, project_id, sprint_id, story_points)
SELECT
    ideas.title || ' #' || selected.sequence,
    ideas.description,
    selected.story_status,
    selected.project_id,
    selected.id,
    selected.points
FROM selected
JOIN ideas ON ideas.number = selected.idea_number;
