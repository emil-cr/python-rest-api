INSERT INTO tasks (title, completed, project_id)
SELECT seed.title, seed.completed, projects.id
FROM projects
CROSS JOIN (
    VALUES
        ('Explore the API documentation', FALSE, 1),
        ('Create your first task', FALSE, 2),
        ('Set up the database', TRUE, 3)
) AS seed (title, completed, position)
WHERE projects.name COLLATE "C" = 'Default project'
ORDER BY seed.position;
