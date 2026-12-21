CREATE TABLE stories (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'New',
    project_id INTEGER NOT NULL,
    sprint_id INTEGER,
    story_points INTEGER,
    CONSTRAINT stories_valid_status CHECK (
        status IN ('New', 'In preparation', 'Development', 'Test', 'Completed', 'Closed')
    ),
    CONSTRAINT stories_nonnegative_points CHECK (story_points >= 0),
    CONSTRAINT fk_stories_project
        FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE RESTRICT,
    CONSTRAINT fk_stories_sprint
        FOREIGN KEY (sprint_id, project_id)
        REFERENCES sprints (id, project_id) ON DELETE RESTRICT
);
