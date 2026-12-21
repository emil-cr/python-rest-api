CREATE TABLE sprints (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE GENERATED ALWAYS AS (start_date + 13) STORED NOT NULL,
    state VARCHAR(6) NOT NULL DEFAULT 'New',
    project_id INTEGER NOT NULL,
    CONSTRAINT sprints_valid_state CHECK (state IN ('New', 'active', 'closed')),
    CONSTRAINT fk_sprints_project
        FOREIGN KEY (project_id) REFERENCES projects (id) ON DELETE RESTRICT
);
