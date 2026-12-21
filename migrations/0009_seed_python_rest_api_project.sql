INSERT INTO projects (name, description)
VALUES ('Python rest api', 'Project for the Python REST API.')
ON CONFLICT (name COLLATE "C") DO NOTHING;
